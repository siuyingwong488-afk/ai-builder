import os, json, base64, sys, re, httpx

TOKEN = os.environ.get("GITHUB_TOKEN", "")
REPO = os.environ.get("REPO", "")
ISSUE = os.environ.get("ISSUE_NUMBER", "")
CF_ID = os.environ.get("CF_ACCOUNT_ID", "")
CF_TOKEN = os.environ.get("CF_API_TOKEN", "")

COMMENT = (os.environ.get("COMMENT_BODY") or "").strip()
ISSUE_FULL = (
    os.environ.get("ISSUE_TITLE", "") + "\n" + os.environ.get("ISSUE_BODY", "")
).strip()

if not COMMENT or COMMENT.lower() in ("retry", "重試", "再試"):
    TASK = ISSUE_FULL or "幫我做一個實用網頁應用"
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
    body = {
        "message": msg,
        "content": base64.b64encode(text.encode("utf-8")).decode(),
    }
    if sha:
        body["sha"] = sha
    r = httpx.put(url, headers=H, json=body, timeout=30)
    r.raise_for_status()
    print(f"PUT OK: {path} ({len(text)} chars)", flush=True)
    return f"OK {path}"


def comment(text):
    r = httpx.post(
        f"{API}/repos/{REPO}/issues/{ISSUE}/comments",
        headers=H,
        json={"body": text},
        timeout=30,
    )
    r.raise_for_status()
    print("COMMENT OK", flush=True)
    return "OK"


def ask_cf_ai(prompt):
    url = f"https://api.cloudflare.com/client/v4/accounts/{CF_ID}/ai/run/@cf/qwen/qwen2.5-coder-32b-instruct"
    headers = {
        "Authorization": f"Bearer {CF_TOKEN}",
        "Content-Type": "application/json",
    }
    system_prompt = (
        "你係專業全端網頁工程師。"
        "根據用戶需求生成一個完整、單檔自包含、可直接打開使用嘅 HTML5 應用程式。"
        "所有 CSS 同 JavaScript 必須內嵌喺同一個 HTML 檔案入面。"
        "介面要現代、簡潔、支援手機觸控同電腦使用。"
        "只輸出 HTML 代碼本身，由 <!DOCTYPE html> 開始到 </html> 結束，"
        "絕對唔好加 markdown code fence（唔好加 ```），亦唔好加任何解釋文字。"
    )
    payload = {
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": prompt},
        ],
        "max_tokens": 4096,
        "temperature": 0.2,
    }
    r = httpx.post(url, headers=headers, json=payload, timeout=90)
    print(f"CF AI status={r.status_code}", flush=True)
    if r.status_code != 200:
        print("CF AI err:", r.text[:500], flush=True)
        return None
    data = r.json()
    if not data.get("success"):
        print("CF AI fail:", str(data)[:500], flush=True)
        return None
    return data.get("result", {}).get("response", "")


def extract_html(text):
    if not text:
        return ""
    # 移除可能出現嘅 markdown code fence
    text = re.sub(r"^```[a-zA-Z]*\s*", "", text.strip())
    text = re.sub(r"\s*```$", "", text.strip())
    m = re.search(r"<!DOCTYPE html>.*?</html>", text, re.S | re.I)
    if m:
        return m.group(0)
    m = re.search(r"<html.*?</html>", text, re.S | re.I)
    if m:
        return "<!DOCTYPE html>\n" + m.group(0)
    return ""


prompt = f"""請根據以下用戶需求，生成一個完整可用嘅網頁應用程式：

用戶需求：
{TASK}

輸出要求：
- 完整 HTML5 單檔（內嵌 CSS + JS）
- 手機同電腦都用得
- 功能完整，一打開就可用
- 只輸出 <!DOCTYPE html> 到 </html>，唔好有其他字"""

ai_text = ask_cf_ai(prompt)
html = extract_html(ai_text)

if len(html) < 200:
    print("AI output invalid, dump:", str(ai_text)[:500], flush=True)
    comment(
        "❌ AI 今次生成唔到有效 HTML（可能太複雜或者額度用完）。\n"
        "請試下簡化需求，或者留言 `retry` 再試一次。"
    )
    sys.exit(1)

put("docs/index.html", html, f"agent: build app for issue #{ISSUE}")
comment(
    f"✅ 已完成你嘅應用程式！\n\n"
    f"🌐 網址：https://{OWNER}.github.io/{NAME}/\n\n"
    f"⏳ 等 1–2 分鐘 GitHub Pages 部署完成就可以打開使用。\n"
    f"👉 如果改完想再生成新功能，直接喺呢度留言你嘅新需求。"
)
