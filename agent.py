import os, json, base64, sys, httpx
from openai import OpenAI

TOKEN = os.environ["GITHUB_TOKEN"]
REPO = os.environ["REPO"]
ISSUE = os.environ["ISSUE_NUMBER"]
TASK = (os.environ.get("COMMENT_BODY") or (os.environ.get("ISSUE_TITLE","") + "\n" + os.environ.get("ISSUE_BODY",""))).strip()
if not TASK: sys.exit(0)

API = "https://api.github.com"
H = {"Authorization": f"Bearer {TOKEN}", "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
OWNER, NAME = REPO.split("/")

def put(path, text, msg):
    url = f"{API}/repos/{REPO}/contents/{path}"
    sha = None
    r = httpx.get(url, headers=H, timeout=30)
    if r.status_code == 200: sha = r.json().get("sha")
    body = {"message": msg, "content": base64.b64encode(text.encode()).decode()}
    if sha: body["sha"] = sha
    r = httpx.put(url, headers=H, json=body, timeout=30)
    r.raise_for_status()
    return f"OK {path}"

def read(path):
    r = httpx.get(f"{API}/repos/{REPO}/contents/{path}", headers=H, timeout=30)
    if r.status_code != 200: return f"ERR {r.status_code}"
    return base64.b64decode(r.json()["content"]).decode("utf-8", "ignore")

def comment(text):
    r = httpx.post(f"{API}/repos/{REPO}/issues/{ISSUE}/comments", headers=H, json={"body": text}, timeout=30)
    r.raise_for_status()
    return "OK"

def list_files(dir=""):
    r = httpx.get(f"{API}/repos/{REPO}/contents/{dir}".rstrip("/"), headers=H, timeout=30)
    if r.status_code != 200: return "(空)"
    d = r.json()
    return "\n".join(x["path"] for x in d) if isinstance(d, list) else d["path"]

tools = {"put": put, "read": read, "comment": comment, "list_files": list_files}
schema = [
    {"type":"function","function":{"name":"put","description":"寫入檔案並commit","parameters":{"type":"object","properties":{"path":{"type":"string"},"text":{"type":"string"},"msg":{"type":"string"}},"required":["path","text","msg"]}}},
    {"type":"function","function":{"name":"read","description":"讀取檔案","parameters":{"type":"object","properties":{"path":{"type":"string"}},"required":["path"]}}},
    {"type":"function","function":{"name":"comment","description":"回覆issue","parameters":{"type":"object","properties":{"text":{"type":"string"}},"required":["text"]}}},
    {"type":"function","function":{"name":"list_files","description":"列出檔案","parameters":{"type":"object","properties":{"dir":{"type":"string"}}}}}
]

system = f"""你係自主AI工程師，倉庫係{REPO}。
規則：
1. 直接呼叫put寫入檔案到 docs/ 目錄，唔好只講計劃。
2. 收款圖已放 docs/pay.jpg，遊戲引用 ./pay.jpg，價錢 HK$9.90，解鎖碼 GAME888，免費玩3局後彈付費牆。
3. 寫完必須呼叫comment回覆：
   網址 https://{OWNER}.github.io/{NAME}/
   簡短使用說明
   提醒等1-2分鐘部署
4. 用繁體中文。
5. 做到啲咩就寫，做唔到嘅（登入/收款）如實講。"""

client = OpenAI(base_url="https://models.github.ai/inference", api_key=TOKEN)
msgs = [{"role":"system","content":system},{"role":"user","content":TASK}]

for _ in range(15):
    m = client.chat.completions.create(model="openai/gpt-4o-mini", messages=msgs, tools=schema, temperature=0.3).choices[0].message
    msgs.append(m)
    if not m.tool_calls:
        if m.content: comment(m.content)
        break
    for tc in m.tool_calls:
        name = tc.function.name
        args = json.loads(tc.function.arguments or "{}")
        try: res = tools[name](**args)
        except Exception as e: res = f"ERROR: {e}"
        msgs.append({"role":"tool","tool_call_id":tc.id,"content":str(res)[:6000]})
