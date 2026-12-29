import os, json, base64, sys, re, httpx

TOKEN = os.environ.get("GITHUB_TOKEN", "")
REPO = os.environ.get("REPO", "")
ISSUE = os.environ.get("ISSUE_NUMBER", "")
COMMENT = (os.environ.get("COMMENT_BODY") or "").strip()
ISSUE_FULL = (
    os.environ.get("ISSUE_TITLE", "") + "\n" + os.environ.get("ISSUE_BODY", "")
).strip()

if not COMMENT or COMMENT.lower() in ("retry", "重試", "再試"):
    TASK = ISSUE_FULL or "幫我做一個收費遊戲"
else:
    TASK = COMMENT

API = "https://api.github.com"
H = {
    "Authorization": f"Bearer {TOKEN}",
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28",
}
OWNER, NAME = REPO.split("/")

def put(path, text, msg="update"):
    url = f"{API}/repos/{REPO}/contents/{path}"
    sha = None
    r = httpx.get(url, headers=H, timeout=30)
    if r.status_code == 200:
        sha = r.json().get("sha")
    body = {"message": msg, "content": base64.b64encode(text.encode("utf-8")).decode()}
    if sha:
        body["sha"] = sha
    r = httpx.put(url, headers=H, json=body, timeout=30)
    r.raise_for_status()
    print(f"PUT OK: {path} ({len(text)} chars)", flush=True)
    return f"OK {path}"

def read(path):
    r = httpx.get(f"{API}/repos/{REPO}/contents/{path}", headers=H, timeout=30)
    if r.status_code != 200:
        return f"ERR {r.status_code}"
    return base64.b64decode(r.json()["content"]).decode("utf-8", "ignore")

def comment(text):
    r = httpx.post(
        f"{API}/repos/{REPO}/issues/{ISSUE}/comments",
        headers=H, json={"body": text}, timeout=30
    )
    r.raise_for_status()
    print("COMMENT OK", flush=True)
    return "OK"

def list_files(dir=""):
    r = httpx.get(f"{API}/repos/{REPO}/contents/{dir}".rstrip("/"), headers=H, timeout=30)
    if r.status_code != 200:
        return "(空)"
    d = r.json()
    if isinstance(d, list):
        return "\n".join(x["path"] for x in d)
    return d.get("path", "")

tools = {"put": put, "read": read, "comment": comment, "list_files": list_files}

schema = [
    {"type":"function","function":{"name":"put","description":"寫入檔案並commit","parameters":{"type":"object","properties":{"path":{"type":"string"},"text":{"type":"string"},"msg":{"type":"string"}},"required":["path","text","msg"]}}},
    {"type":"function","function":{"name":"read","description":"讀取檔案","parameters":{"type":"object","properties":{"path":{"type":"string"}},"required":["path"]}}},
    {"type":"function","function":{"name":"comment","description":"回覆issue","parameters":{"type":"object","properties":{"text":{"type":"string"}},"required":["text"]}}},
    {"type":"function","function":{"name":"list_files","description":"列出檔案","parameters":{"type":"object","properties":{"dir":{"type":"string"}}}}}
]

system = f"""你係自主AI工程師，倉庫係 {REPO}。
規則：
1. 直接呼叫 put 寫入檔案到 docs/ 目錄，唔好只講計劃。
2. 收款圖已放 docs/pay.jpg，遊戲引用 ./pay.jpg，價錢 HK$9.90，解鎖碼 GAME888，免費玩3局後彈付費牆。
3. 寫完必須呼叫 comment 回覆：
   網址 https://{OWNER}.github.io/{NAME}/
   簡短使用說明
   提醒等1-2分鐘部署
4. 用繁體中文。
5. 只寫 docs/index.html (單檔自包含 HTML 遊戲，Canvas 打磚塊，手機觸控可玩，深色主題)。
"""

def call_github_models(msgs):
    url = "https://models.github.ai/inference/chat/completions"
    headers = {
        "Authorization": f"Bearer {TOKEN}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    for model in ["openai/gpt-4o-mini", "openai/gpt-4.1-mini"]:
        payload = {"model": model, "messages": msgs, "tools": schema, "temperature": 0.3, "stream": False}
        try:
            r = httpx.post(url, headers=headers, json=payload, timeout=60)
            body = r.text.strip()
            print(f"GH Models {model}: status={r.status_code}, body_len={len(body)}", flush=True)
            if r.status_code != 200:
                print("GH Models err:", body[:300], flush=True)
                continue
            if not body:
                print("GH Models empty body, skip", flush=True)
                continue
            try:
                data = r.json()
            except Exception as e:
                print(f"GH Models JSON decode error: {e}, body={body[:300]}", flush=True)
                continue
            if data.get("choices"):
                return data["choices"][0]["message"]
            print("GH Models no choices:", str(data)[:300], flush=True)
        except Exception as e:
            print("GH Models exception:", e, flush=True)
    return None

def fallback_pollinations(task):
    prompt = f"""你係網頁遊戲工程師。請完成以下任務：
{task}

要求：
- 輸出一個完整 HTML 檔案，路徑 docs/index.html
- 單檔自包含 HTML+CSS+JS
- 打磚塊遊戲，Canvas，支援手機觸控同鍵盤左右
- 免費玩3局，之後顯示付費牆：圖片 ./pay.jpg、價錢 HK$9.90、解鎖碼 GAME888，輸入正確解鎖碼 localStorage 永久解鎖
- 深色主題，繁體中文

嚴格用以下格式輸出，唔好有其他字：
===FILE:docs/index.html===
(HTML完整代碼)
===END===
"""
    url = "https://gen.pollinations.ai/v1/chat/completions"
    headers = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"}
    payload = {"model": "openai/gpt-oss-20b", "messages": [{"role": "user", "content": prompt}], "temperature": 0.3, "stream": False}
    try:
        r = httpx.post(url, headers=headers, json=payload, timeout=90)
        body = r.text.strip()
        print(f"Pollinations status={r.status_code}, body_len={len(body)}", flush=True)
        if r.status_code != 200 or not body:
            print("Pollinations err:", body[:300], flush=True)
            return None
        data = r.json()
        return data["choices"][0]["message"]["content"]
    except Exception as e:
        print("Pollinations exception:", e, flush=True)
        return None

msgs = [
    {"role": "system", "content": system},
    {"role": "user", "content": TASK},
]
used_llm = False
for _ in range(12):
    m = call_github_models(msgs)
    if not m:
        break
    used_llm = True
    msgs.append(m)
    tcs = m.get("tool_calls")
    if not tcs:
        if m.get("content"):
            comment(m["content"])
        break
    for tc in tcs:
        name = tc["function"]["name"]
        try:
            args = json.loads(tc["function"].get("arguments") or "{}")
        except Exception:
            args = {}
        try:
            res = tools[name](**args)
        except Exception as e:
            res = f"ERROR: {e}"
        msgs.append({"role": "tool", "tool_call_id": tc["id"], "content": str(res)[:6000]})

if not used_llm:
    print("Using Pollinations fallback...", flush=True)
    text = fallback_pollinations(TASK)
    if not text:
        comment("❌ 兩個 AI API 都連唔到，請遲啲再試。")
        sys.exit(1)
    m = re.search(r"===FILE:(.*?)===\s*(.*?)\s*===END===", text, re.S)
    if not m:
        comment(f"❌ 解析失敗：\n{text[:500]}")
        sys.exit(1)
    path = m.group(1).strip()
    content = m.group(2).strip()
    put(path, content, "agent: create game")
    comment(f"✅ 完成！\n網址：https://{OWNER}.github.io/{NAME}/\n解鎖碼：GAME888\n等 1-2 分鐘 Pages 部署完成就玩得。")
