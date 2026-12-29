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
    payload = {
        "messages": [
            {"role": "system", "content": "你係網頁遊戲工程師，只輸出代碼，唔好解釋。"},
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


# 保底：完整可玩嘅收費打磚塊遊戲
FALLBACK_HTML = """<!DOCTYPE html>
<html lang="zh-HK">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>磚塊大師 - 收費版</title>
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{background:#0d1117;color:#e6edf3;font-family:system-ui;display:flex;align-items:center;justify-content:center;min-height:100vh;padding:12px}
#wrap{position:relative;width:min(800px,96vw)}
canvas{background:#161b22;border-radius:12px;display:block;width:100%;height:auto;touch-action:none}
#hud{position:absolute;top:10px;left:14px;font-size:12px;color:#8b949e}
#overlay{position:absolute;inset:0;background:rgba(13,17,23,.96);border-radius:12px;display:none;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:20px;gap:10px}
#overlay.show{display:flex}
#overlay h2{font-size:22px}
#overlay p{color:#8b949e;font-size:13px;line-height:1.6}
.btn{background:#238636;color:#fff;border:none;padding:11px 26px;border-radius:8px;font-size:15px;font-weight:600}
.btn.alt{background:#30363d}
.qr{width:190px;height:190px;object-fit:contain;background:#fff;border-radius:10px;padding:6px}
#code{width:190px;padding:10px;border-radius:8px;border:1px solid #30363d;background:#0d1117;color:#e6edf3;text-align:center;font-size:16px;text-transform:uppercase}
#msg{font-size:13px;color:#f85149;min-height:18px}
.price{font-size:18px;font-weight:700;color:#3fb950}
</style>
</head>
<body>
<div id="wrap">
  <canvas id="c" width="800" height="600"></canvas>
  <div id="hud"></div>
  <div id="overlay"></div>
</div>
<script>
const UNLOCK_CODE = "GAME888", PAY_URL = "./pay.jpg", PRICE = "HK$9.90", FREE_TRIES = 3;
const c=document.getElementById('c'),ctx=c.getContext('2d'),W=c.width,H=c.height;
const overlay=document.getElementById('overlay'),hud=document.getElementById('hud');
const unlocked=()=>localStorage.getItem('brick_unlocked')==='1';
const getTries=()=>+(localStorage.getItem('brick_tries')||0);
const setTries=n=>localStorage.setItem('brick_tries',n);
let paddle,ball,bricks,score,lives,state,animId;
const keys={left:false,right:false};
function buildBricks(){
  bricks=[];const cols=8,rows=5,pad=8,offTop=70,offLeft=40,bh=26;
  const bw=(W-offLeft*2-pad*(cols-1))/cols;
  const colors=['#f85149','#d29922','#3fb950','#58a6ff','#bc8cff'];
  for(let r=0;r<rows;r++)for(let col=0;col<cols;col++){
    const hp=r<2?2:1;
    bricks.push({x:offLeft+col*(bw+pad),y:offTop+r*(bh+pad),w:bw,h:bh,hp,maxHp:hp,color:colors[r]});
  }
}
function resetBall(){ball.x=paddle.x+paddle.w/2;ball.y=paddle.y-ball.r-2;ball.vx=4.5*(Math.random()>.5?1:-1);ball.vy=-4.5;}
function initGame(){paddle={w:110,h:14,x:W/2-55,y:H-40,speed:7};ball={x:W/2,y:H-70,r:8,vx:4.5,vy:-4.5};score=0;lives=3;buildBricks();state='play';}
function update(){
  if(keys.left)paddle.x-=paddle.speed;if(keys.right)paddle.x+=paddle.speed;
  paddle.x=Math.max(0,Math.min(W-paddle.w,paddle.x));
  ball.x+=ball.vx;ball.y+=ball.vy;
  if(ball.x-ball.r<0){ball.x=ball.r;ball.vx*=-1;}
  if(ball.x+ball.r>W){ball.x=W-ball.r;ball.vx*=-1;}
  if(ball.y-ball.r<0){ball.y=ball.r;ball.vy*=-1;}
  if(ball.y+ball.r>paddle.y&&ball.y-ball.r<paddle.y+paddle.h&&ball.x>paddle.x&&ball.x<paddle.x+paddle.w&&ball.vy>0){
    ball.y=paddle.y-ball.r;const hit=(ball.x-(paddle.x+paddle.w/2))/(paddle.w/2);
    const sp=Math.hypot(ball.vx,ball.vy),ang=hit*(Math.PI/3);
    ball.vx=sp*Math.sin(ang);ball.vy=-sp*Math.cos(ang);
  }
  for(const b of bricks){
    if(b.hp<=0)continue;
    if(ball.x+ball.r>b.x&&ball.x-ball.r<b.x+b.w&&ball.y+ball.r>b.y&&ball.y-ball.r<b.y+b.h){
      const ox=Math.min(ball.x+ball.r-b.x,b.x+b.w-(ball.x-ball.r));
      const oy=Math.min(ball.y+ball.r-b.y,b.y+b.h-(ball.y-ball.r));
      if(ox<oy)ball.vx*=-1;else ball.vy*=-1;
      b.hp--;score+=10;break;
    }
  }
  if(ball.y-ball.r>H){lives--;if(lives<=0){endGame();return;}resetBall();}
  if(bricks.every(b=>b.hp<=0)){ball.vx*=1.12;ball.vy*=1.12;buildBricks();resetBall();}
}
function draw(){
  ctx.clearRect(0,0,W,H);
  for(const b of bricks||[]){
    if(b.hp<=0)continue;
    ctx.globalAlpha=b.hp/b.maxHp*.6+.4;ctx.fillStyle=b.color;ctx.fillRect(b.x,b.y,b.w,b.h);
  }
  ctx.globalAlpha=1;
  if(paddle){ctx.fillStyle='#e6edf3';ctx.fillRect(paddle.x,paddle.y,paddle.w,paddle.h);}
  if(ball){ctx.fillStyle='#58a6ff';ctx.beginPath();ctx.arc(ball.x,ball.y,ball.r,0,7);ctx.fill();}
  hud.textContent=`得分 ${score||0} · 生命 ${lives??'-'} · ${unlocked()?'已解鎖':`免費剩 ${Math.max(0,FREE_TRIES-getTries())} 局`}`;
}
function loop(){cancelAnimationFrame(animId);(function frame(){if(state==='play')update();draw();if(state==='play')animId=requestAnimationFrame(frame);})();}
function hideOverlay(){overlay.classList.remove('show');overlay.innerHTML='';}
function startNewGame(){if(!unlocked()&&getTries()>=FREE_TRIES){showPaywall();return;}if(!unlocked())setTries(getTries()+1);initGame();hideOverlay();loop();}
function endGame(){
  state='over';overlay.classList.add('show');
  const left=unlocked()?'∞':Math.max(0,FREE_TRIES-getTries());
  overlay.innerHTML=`<h2>遊戲結束</h2><p>得分 <b>${score}</b></p><p>${unlocked()?'已解鎖 · 無限局':`剩餘免費局數：${left}`}</p><button class="btn" id="againBtn">再來一局</button>${unlocked()?'':'<button class="btn alt" id="buyBtn">解鎖無限局</button>'}`;
  document.getElementById('againBtn').onclick=startNewGame;
  const buy=document.getElementById('buyBtn');if(buy)buy.onclick=showPaywall;
}
function showPaywall(){
  state='menu';overlay.classList.add('show');
  overlay.innerHTML=`<h2>🔒 免費次數用完</h2><p>免費版可玩 ${FREE_TRIES} 局。<br>付款 <span class="price">${PRICE}</span> 解鎖無限局。</p><img class="qr" src="${PAY_URL}" alt="AlipayHK 收款碼"><p>用 AlipayHK 掃碼付款後，輸入解鎖碼：</p><input id="code" placeholder="輸入解鎖碼" maxlength="16"><button class="btn" id="unlockBtn">解鎖</button><button class="btn alt" id="closeBtn">先玩到這</button><div id="msg"></div>`;
  document.getElementById('unlockBtn').onclick=()=>{
    const v=document.getElementById('code').value.trim().toUpperCase();
    if(v===UNLOCK_CODE){localStorage.setItem('brick_unlocked','1');startNewGame();}
    else{document.getElementById('msg').textContent='解鎖碼錯誤';}
  };
  document.getElementById('closeBtn').onclick=hideOverlay;
}
function showMenu(){
  overlay.classList.add('show');
  overlay.innerHTML=`<h2>🧱 磚塊大師</h2><p>用擋板反彈小球，清空所有磚塊。<br>${unlocked()?'已解鎖無限局。':`免費可玩 ${FREE_TRIES} 局。`}</p><button class="btn" id="startBtn">開始遊戲</button>${unlocked()?'':'<button class="btn alt" id="buyBtn">解鎖無限局</button>'}`;
  document.getElementById('startBtn').onclick=startNewGame;
  const buy=document.getElementById('buyBtn');if(buy)buy.onclick=showPaywall;
}
addEventListener('keydown',e=>{if(e.key==='ArrowLeft')keys.left=true;if(e.key==='ArrowRight')keys.right=true;});
addEventListener('keyup',e=>{if(e.key==='ArrowLeft')keys.left=false;if(e.key==='ArrowRight')keys.right=false;});
c.addEventListener('touchmove',e=>{e.preventDefault();const r=c.getBoundingClientRect();const x=(e.touches[0].clientX-r.left)*(W/r.width);if(paddle&&state==='play')paddle.x=Math.max(0,Math.min(W-paddle.w,x-paddle.w/2));},{passive:false});
showMenu();draw();
</script>
</body>
</html>"""

prompt = f"""根據以下任務生成一個完整、單檔自包含嘅 HTML5 遊戲，直接輸出完整 HTML 代碼，唔好加 markdown 標記：
任務：{TASK}
要求：Canvas 打磚塊、手機觸控可玩、深色主題、免費3局後彈付費牆顯示 ./pay.jpg、價錢 HK$9.90、解鎖碼 GAME888。"""

ai_text = ask_cf_ai(prompt)
html = ""
if ai_text:
    m = re.search(r"<!DOCTYPE html>.*</html>", ai_text, re.S | re.I)
    if m:
        html = m.group(0)
if len(html) < 500 or "GAME888" not in html:
    print("Using fallback HTML", flush=True)
    html = FALLBACK_HTML

put("docs/index.html", html, "agent: generate paid game")
comment(f"✅ 已自動完成收費遊戲！\n\n🌐 網址：https://{OWNER}.github.io/{NAME}/\n🔑 解鎖碼：`GAME888`\n💰 價錢：HK$9.90（免費玩 3 局後彈出你嘅 AlipayHK 收款碼）\n\n⏳ 等 1–2 分鐘俾 GitHub Pages 部署完成，撳上面網址就玩得。")
