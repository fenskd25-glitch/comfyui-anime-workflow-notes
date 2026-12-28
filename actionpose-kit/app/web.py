"""Local web UI for ActionPose (4-section ComfyUI workflow output).
Local browser workbench for recognition and optional ComfyUI generation.
"""
import base64
import json
import os
import sys
import tempfile
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config_store
import comfy_bridge as comfy

# A local snapshot of the fixed 09 nodes. No ComfyUI installation is needed at runtime.
import settings


def story_defaults():
    # Always take public 09 defaults from the packaged workflow, never a previous session.
    file = settings.IMAGE_KIT / "workflows" / comfy.FILES["09"]
    nodes = json.loads(file.read_text(encoding="utf-8-sig"))["nodes"]
    values = {node["id"]: node["widgets_values"][0] for node in nodes if node["id"] in (32, 34)}
    return {"quality": values[32], "negative": values[34]}


STORY09 = story_defaults()

HTML = r"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>ActionPose · 识别与生图</title>
<style>
*{box-sizing:border-box}
body{font:14px/1.6 system-ui,"Microsoft YaHei";max-width:980px;margin:20px auto;padding:0 16px;background:#13161b;color:#e6e8ec}
h1{font-size:20px;margin:0 0 6px}h2{font-size:15px;margin:0 0 8px}
.card{background:#1b1f27;border:1px solid #2a303c;border-radius:10px;padding:14px;margin:12px 0}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
@media(max-width:760px){.grid2{grid-template-columns:1fr}}
textarea,input[type=text],select{width:100%;background:#0f1217;color:#e6e8ec;border:1px solid #323946;border-radius:6px;padding:7px 9px;font:inherit}
textarea{resize:vertical}
button{background:#3b82f6;color:#fff;border:0;border-radius:6px;padding:6px 13px;cursor:pointer;font:inherit;margin:6px 6px 0 0}
button:hover{filter:brightness(1.08)}
button.g{background:#3a414e}button.d{background:#9b3232}button.ok{background:#247a4b}
.row{display:flex;flex-wrap:wrap;gap:10px;align-items:center}
.mast{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}
.mast h1{margin:0;letter-spacing:-.4px;font-size:23px}.mast h1 span{font-size:14px;color:#a7b3c4;font-weight:500;letter-spacing:0}
.local{font-size:12px;color:#9bdcc6}.local:before{content:"";display:inline-block;width:7px;height:7px;border-radius:50%;background:#58cda7;margin:0 7px 1px 0}
.modebar{display:flex;gap:14px;align-items:center;flex-wrap:wrap}
.mode-switch{display:inline-flex;background:#10141b;padding:4px;border:1px solid #303847;border-radius:11px;gap:4px}
.mode-switch button{display:flex;align-items:center;gap:8px;justify-content:center;background:none;color:#aeb8c9;margin:0;padding:9px 24px;font-size:15px;font-weight:600;border-radius:7px}
.mode-switch button:hover{background:#242e3d;color:white}
.mode-switch button[aria-pressed=true]{color:white;background:#2963d6;box-shadow:0 2px 6px #0004}
.mode-switch svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linejoin:round;stroke-linecap:round}
.modebar .row{margin-left:auto}#modeHint{color:#aebbcf;font-size:13px;margin-top:9px}
button:disabled{cursor:default;opacity:.45}input[type=checkbox]{accent-color:#5188f4}
#outWrap h2{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap}
#outMeta{overflow-wrap:anywhere}
.node09 .tools{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-top:10px}
.node09 .tools small{color:#eee;flex:1;min-width:135px}
.node09 .sec-head .primary{background:var(--dot);color:#15181d;border-color:transparent;font-weight:600}
.node09 .tools button{overflow-wrap:anywhere}
#out .video-action{--node:#243750;--cap:#1a293e;--dot:#a4caff}
.node09 .nodeBody input{font-size:14px;padding:9px 11px}
#out details.reference{padding:10px 12px;background:#15191f;margin:14px 0;border-radius:8px}
.reference>summary{cursor:pointer;color:#bdc9df}
@media(max-width:620px){.mode-switch{width:100%}.mode-switch button{flex:1}.modebar .row{margin-left:0}.node09 .tools small{flex-basis:100%}}
pre{white-space:pre-wrap;word-break:break-word;background:#0f1217;border:1px solid #262c36;border-radius:6px;padding:10px;margin:6px 0;font-family:Consolas,monospace;font-size:13px}
.sec{border-left:4px solid #3b82f6;padding-left:12px;margin:12px 0}
.sec.c1{border-color:#22c55e}.sec.c2{border-color:#eab308}.sec.c3{border-color:#a855f7}.sec.c4{border-color:#ef4444}
.sec-head{display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:6px}
.fail{color:#ff8484;background:#2a1719;border:1px solid #5c272b;border-radius:6px;padding:8px 10px;margin:6px 0}
.warn{color:#f5c76e;font-size:13px;margin:4px 0}
.hint{color:#9aa3b2;font-size:12.5px}
.badge{display:inline-block;background:#262d3a;color:#cbd5e1;border-radius:4px;padding:1px 7px;font-size:12px;margin-left:6px}
img.prev{max-width:100%;max-height:420px;border-radius:6px;margin-top:8px;border:1px solid #2c3340}
.subbox{background:#141820;border:1px solid #282f3c;border-radius:8px;padding:10px;margin:8px 0}
.node09{margin:14px 0 0;background:var(--node);border-radius:14px;overflow:hidden;border:1px solid #ffffff19}
.node09.green{--node:#335533;--cap:#223322;--dot:#70e4a0}
.node09.yellow{--node:#665533;--cap:#443322;--dot:#ffcf5c}
.node09.blue{--node:#333355;--cap:#222233;--dot:#79baff}
.node09.red{--node:#553333;--cap:#332222;--dot:#ff747c}
.node09 .sec-head{background:var(--cap);padding:9px 13px;color:#f2f3f4;gap:9px}
.node09 .sec-head b{flex:1;display:flex;align-items:center;gap:9px;min-width:min(270px,100%);font-weight:600}
.node09 .sec-head b:before{content:"";width:13px;height:13px;border-radius:50%;background:radial-gradient(circle at 33% 28%,#ffffff99,transparent 47%),var(--dot);flex:none}
.node09 .nodeBody{padding:12px}
.node09 textarea,.node09 pre{display:block;font:14px/1.58 Consolas,"Microsoft YaHei",monospace;background:#303135;color:#fafafa;border:1px solid #ffffff18;border-radius:9px;padding:12px 14px;margin:0;overflow-wrap:anywhere;white-space:pre-wrap}
.node09 textarea{min-height:96px;field-sizing:content;resize:vertical}
.node09 #yellow{min-height:120px}
.node09 label[for=props]{display:block;margin:9px 0 4px;color:#ffedbf}
.node09 .wd-result{margin-top:9px;padding:9px 12px;background:#302719;border-radius:8px;color:#fff1ca}
.wd-result .row{justify-content:space-between;gap:8px}
.wd-result code{font-size:14px;color:#fff}
.wd-result small{display:block;color:#dec9a0;margin-top:4px}
#wdOption{display:block;margin-top:8px;color:#ffdf93}
#wdOption[hidden]{display:none}
#templates>summary{cursor:pointer;color:#ced6e3;font-size:14px;line-height:1.8}
#templates{margin:10px 2px}
#templates .card{margin:8px 0}
#templates .grid2>div,.inputs>div{min-width:0}
.inputs{gap:22px}
.inputs h2{font-size:16px}
.inputs input[type=file]{max-width:100%;margin-top:3px}
.inputs textarea{display:block;background:#10141c}
.inputs button{margin:9px 6px 0 0}
#textGo{font-weight:600;background:#f2c76c;color:#30240f;padding:7px 15px}
#textGo:disabled{opacity:.6}
#textStatus:not(:empty){margin-top:6px;color:#edcf92}
#outMeta{display:inline-block}
#greenNote:empty,#conflict:empty{display:none}
.node09 textarea:focus{outline:2px solid var(--dot);outline-offset:1px}
.node09 textarea::placeholder{color:#b7bac2}
.node09 button{margin:0;background:#ffffff14;border:1px solid #ffffff31;color:#f3f4f7;padding:4px 11px;border-radius:7px}
.node09 button:not(:disabled):hover,.node09 button[aria-pressed="true"]{color:#10141a;background:var(--dot);border-color:transparent}
.node09 button:disabled{opacity:.45;cursor:default}
.node09 .target{color:var(--dot);font:12px Consolas,monospace}
.node09 .controls{display:flex;gap:8px;flex-wrap:wrap;margin-bottom:10px}
.node09 .note{font-size:13px;color:#f2e8d4;margin:6px 0 0}
.node09 details{margin:7px 0 0;color:#f1e9df;font-size:13px}
.node09 summary{cursor:pointer}
.node09 details pre,.node09 details button{margin-top:7px}
@media(max-width:540px){body{padding:0 8px}.card{padding:10px}.node09 .sec-head b{flex-basis:100%}.grid2>*{min-width:0}}
</style>
<link rel="stylesheet" href="/studio.css">
<div class="mast"><h1>ActionPose <span>／ 识别与生图</span></h1>
  <div class="row"><span class="hint">本机识别用 CPU · 生图用 GPU</span>
    <a class="local" id="connection" href="__COMFY_URL__/" target="_blank" rel="noopener">检测 ComfyUI</a>
    <button class="g" id="connect" hidden onclick="studio.connect()">启动 ComfyUI</button>
  </div>
</div>
<div class="card">
  <div class="modebar">
    <div class="mode-switch" role="group" aria-label="输出模式">
      <button id="mode-image" aria-pressed="true" onclick="setMode('image')">
        <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8.5" cy="8.5" r="1.6"/><path d="M3 17l5-5 4 4 4-6 5 6"/></svg>图片</button>
      <button id="mode-video" aria-pressed="false" onclick="setMode('video')">
        <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="2" y="5" width="14" height="14" rx="3"/><path d="M16 10l6-4v12l-6-4z"/></svg>视频</button>
    </div>
    <span class="row">
      <label for="w">主动作权重</label>
      <input type="text" id="w" value="1.3" style="width:58px">
      <label title="少于两个可用骨架时拒识"><input type="checkbox" id="two" onchange="updateWdOption()"> 双人图模式</label>
    </span>
  </div>
  <div id="modeHint"></div>
</div>

<details id="templates">
<summary>人物与场景模板　<span class="hint">选择已有模板，或保存常用外貌、服装和场景</span></summary>
<div class="grid2">
  <div class="card">
    <h2 id="charTitle">人物外貌与衣服</h2>
    <div class="row" style="margin-bottom:6px">
      <select id="charSel" style="flex:1" onchange="pickTpl('characters')"></select>
      <button class="g" style="margin:0" onclick="newTpl('characters')">新建</button>
      <button class="d" style="margin:0" onclick="delTpl('characters')">删除</button>
    </div>
    <input type="text" id="charName" placeholder="角色模板名称" style="margin-bottom:6px">
    <textarea id="charPrompt" rows="3" placeholder="填写发色、瞳色、饰品、体型、固定服装（不要写动作词）" oninput="onEditTpl()"></textarea>
    <div id="charWarn" class="warn"></div>
    <div class="row">
      <button class="ok" onclick="saveTpl('characters',false)">保存修改</button>
      <button class="g" onclick="saveTpl('characters',true)">另存为新模板</button>
      <span id="charMsg" class="hint"></span>
    </div>
  </div>

  <div class="card">
    <h2 id="sceneTitle">场景与光线</h2>
    <div class="row" style="margin-bottom:6px">
      <select id="sceneSel" style="flex:1" onchange="pickTpl('scenes')"></select>
      <button class="g" style="margin:0" onclick="newTpl('scenes')">新建</button>
      <button class="d" style="margin:0" onclick="delTpl('scenes')">删除</button>
    </div>
    <input type="text" id="sceneName" placeholder="场景模板名称" style="margin-bottom:6px">
    <textarea id="scenePrompt" rows="3" placeholder="选择场景骨架并补充光线、道具、氛围细节" oninput="onEditTpl()"></textarea>
    <div class="row">
      <button class="ok" onclick="saveTpl('scenes',false)">保存修改</button>
      <button class="g" onclick="saveTpl('scenes',true)">另存为新模板</button>
      <span id="sceneMsg" class="hint"></span>
    </div>
  </div>
</div>

</details>
<div class="card">
  <div class="grid2 inputs">
    <div>
      <h2><label for="t">用中文说动作</label></h2>
      <textarea id="t" rows="3" placeholder="例如：侧身坐着，左手托腮，右手放在膝盖上"></textarea>
      <button id="textGo" onclick="goText()">生成动作提示词</button><button class="g" id="textDraw" onclick="goText(true)">06 描述并生图</button>
      <div id="textStatus" class="hint" role="status"></div>
      <div class="hint">可选功能 · 需要本机 Ollama 和 qwen3:8b　Ctrl + Enter 只出提示词</div>
    </div>
    <div>
      <h2>图片 / 视频识别</h2>
      <input type="file" id="f" accept="image/*,video/*" onchange="studio.selectFile()">
      <label id="wdOption"><input type="checkbox" id="wd14" checked> WD14 补词 · 只识别时给建议，识别并生图时自动采用</label>
      <div><button id="fileDraw" onclick="goFile(true)">识别并生图</button><button id="fileGo" class="g" onclick="goFile()">只识别</button>
        <span id="st" class="hint" role="status"></span></div>
      <div class="hint" style="margin-top:6px">只识别后可在下方改词，再用当前提示词生图。素材只在本机处理。</div>
    </div>
  </div>
</div>

<section class="card" id="studio" aria-label="本机生图">
  <div class="studio-tools">
    <label for="workflow">生图工作流</label>
    <select id="workflow" onchange="studio.configure()">
      <option value="story">09 图生图 · 剧情延展</option>
      <option value="replace">09 图生图 · 更换人物</option>
      <option value="standard">06 文生图 · 标准</option>
      <option value="2k">06 文生图 · 2K 精修</option>
    </select>
    <select id="strength" aria-label="剧情画面变化程度">
      <option value="close">贴近原图 · 0.24</option>
      <option value="gentle">轻微变化 · 0.38</option>
      <option value="medium">适度变化 · 0.60</option>
      <option value="original">沿用工作流原值</option>
    </select>
    <label id="ratioOption"><input id="follow" type="checkbox" checked> 跟随原图比例</label>
    <select id="wear" aria-label="服装处理" hidden onchange="studio.configure()">
      <option value="keep">保留原衣</option>
      <option value="workflow">按工作流已保存的穿搭</option>
      <option value="prompt">按提示词穿搭</option>
      <option value="design">指定穿搭</option>
    </select>
    <button id="draw" onclick="studio.generate()" disabled>用当前提示词生图</button>
    <button id="cancelDraw" hidden class="d" onclick="studio.cancel()">取消本次</button>
  </div>
  <div id="replacement" hidden>
    <label for="swapWho">新人物</label>
    <input type="text" id="swapWho" placeholder="例如 adult woman, dark blue hair, amber eyes，留空时用已填写的人物模板" oninput="studio.update()">
  </div>
  <div id="wardrobe" hidden><div id="clothes"></div>
    <div class="hint">左右按人物自己的方向。这里的设置由 06 和 09 共用，切换工作流时保留。</div>
  </div>
  <p class="hint" id="workflowHelp"></p>
  <div id="comparison">
    <figure>
      <figcaption><strong id="sourceTitle">原图</strong><span id="sourceSize"></span></figcaption>
      <a id="sourceLink" target="_blank" rel="noopener" class="canvas">
        <span id="sourceHint">选择图片后在这里预览</span><img alt="原图" id="sourceImage" hidden>
      </a>
    </figure>
    <figure>
      <figcaption><strong>生成图</strong><span id="resultSize"></span><a id="saveImage" hidden download>下载 PNG</a></figcaption>
      <a id="resultLink" target="_blank" rel="noopener" class="canvas">
        <span id="resultHint">识别并生图后自动显示</span><img alt="ComfyUI 生成图" id="resultImage" hidden>
      </a>
    </figure>
  </div>
  <div class="jobline"><span id="jobStatus" role="status"></span><span id="elapsed"></span></div>
  <details id="sent" hidden><summary>查看本次发送的提示词</summary><pre id="sentText"></pre></details>
</section>

<div class="card" id="outWrap">
  <h2><span id="outTitle">图片提示词</span><span id="outMeta" class="hint" style="font-weight:normal;margin-left:8px"></span></h2>
  <div id="out"></div>
</div>

<script src="/studio.js"></script>
<script>
const $=id=>document.getElementById(id);
let family='anima', tpls={characters:[],scenes:[]}, baseNeg='', lastData=null, lastKind='none';
let mode='image', storyDefaults=null;
const storyDraft={green:null,blue:null,template:null,shot:'first',edits:{},props:{},wan:{}};
const ACT_RE=/\b(standing|sitting|lying|kneeling|crouching|squatting|leaning|looking back|over shoulder|raising|lifted|propped|running|jumping|walking|hugging|reaching|waving|pointing|holding|bending|turning)\b/ig;

function esc(s){return String(s??'').replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}

function copyText(text,btn){
  const done=()=>{
    if(!btn)return;
    if(!btn.dataset.label)btn.dataset.label=btn.textContent;
    btn.textContent='已复制 ✓';
    clearTimeout(btn.copyTimer);
    btn.copyTimer=setTimeout(()=>btn.textContent=btn.dataset.label,1100);
  };
  if(navigator.clipboard&&navigator.clipboard.writeText){
    navigator.clipboard.writeText(text).then(done).catch(()=>fallbackCopy(text,done));
  }else{fallbackCopy(text,done)}
}
function fallbackCopy(text,cb){
  const ta=document.createElement('textarea');ta.value=text;document.body.appendChild(ta);ta.select();
  try{document.execCommand('copy')}catch(e){}document.body.removeChild(ta);cb();
}

function updateWdOption(){
  $('wd14').disabled=$('two').checked;
  $('wdOption').style.opacity=$('two').checked?'.5':'1';
}

function setMode(next){
  mode=next;
  family=mode==='image'?'anima':'wan';
  for(const key of ['image','video'])$('mode-'+key).setAttribute('aria-pressed',String(mode===key));
  $('modeHint').textContent=mode==='image'
    ? '06 文生图和 09 图生图可直接生成，也可按颜色复制。SDXL 继续使用分段复制。'
    : 'Wan（08/10 视频）　08 图生视频用动作句，配音与对口型在 ComfyUI 中设置。10 双视频衔接用过渡句。';
  $('outTitle').textContent=mode==='image'?'图片提示词 · Anima（06/07/09）与 SDXL':'视频提示词 · Wan';
  studio.configure();
  renderOut();
}

async function loadTemplates(keepChar,keepScene){
  const r=await fetch('/api/templates'); const j=await r.json();
  tpls={characters:j.characters||[],scenes:j.scenes||[]};
  baseNeg=j.base_negative||'';
  storyDefaults=j.story09;
  studio.examples=j.examples||[];
  fillSelect('characters',keepChar);
  fillSelect('scenes',keepScene);
  renderOut();
}

function fillSelect(kind,keepId){
  const sel=$(kind==='characters'?'charSel':'sceneSel');
  const list=tpls[kind]||[];
  sel.innerHTML=list.map(x=>`<option value="${esc(x.id)}">${esc(x.name)}</option>`).join('');
  if(keepId&&list.some(x=>x.id===keepId))sel.value=keepId;
  pickTpl(kind);
}

function pickTpl(kind){
  const sel=$(kind==='characters'?'charSel':'sceneSel');
  const item=(tpls[kind]||[]).find(x=>x.id===sel.value);
  if(kind==='characters'){
    $('charName').value=item?item.name:'';
    $('charPrompt').value=item?item.prompt:'';
    checkCharWarn();
  }else{
    $('sceneName').value=item?item.name:'';
    $('scenePrompt').value=item?item.prompt:'';
  }
  renderOut();
}

function newTpl(kind){
  if(kind==='characters'){$('charSel').value='';$('charName').value='';$('charPrompt').value='';checkCharWarn()}
  else{$('sceneSel').value='';$('sceneName').value='';$('scenePrompt').value=''}
  renderOut();
}

function checkCharWarn(){
  const m=[...new Set((($('charPrompt').value||'').match(ACT_RE)||[]).map(x=>x.toLowerCase()))];
  $('charWarn').innerText=m.length?('硬规矩提示：外貌框应零动作描写，检测到疑似动作词：'+m.join(', ')):'';
}
function onEditTpl(){checkCharWarn();renderOut();}

async function saveTpl(kind,asNew){
  const isC=kind==='characters';
  const id=asNew?'':($(isC?'charSel':'sceneSel').value||'');
  const name=$(isC?'charName':'sceneName').value.trim();
  const prompt=$(isC?'charPrompt':'scenePrompt').value.trim();
  const msg=$(isC?'charMsg':'sceneMsg');
  if(!name){msg.innerText='请先填模板名';return}
  const r=await fetch('/api/templates',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({kind,id,name,prompt})});
  const j=await r.json();
  if(j.error){msg.innerText='保存失败：'+j.error;return}
  msg.innerText='已保存到本地配置 ✓';setTimeout(()=>msg.innerText='',2000);
  await loadTemplates(isC?j.item.id:$('charSel').value, isC?$('sceneSel').value:j.item.id);
}

async function delTpl(kind){
  const isC=kind==='characters';
  const id=$(isC?'charSel':'sceneSel').value;
  if(!id)return;
  const r=await fetch('/api/templates?kind='+kind+'&id='+encodeURIComponent(id),{method:'DELETE'});
  const j=await r.json();
  if(j.error){alert(j.error);return}
  await loadTemplates();
}

function currentNegInfo(familyName=family){
  if(lastData&&lastData.negatives&&lastData.negatives[familyName])return lastData.negatives[familyName];
  if(lastData&&lastData.negative)return {full:lastData.negative,base:lastData.negative_base||baseNeg,pose_extra:lastData.negative_pose_extra||'',family_extra:lastData.negative_family_extra||'',matched_tags:lastData.negative_matched_tags||[]};
  return {full:baseNeg,base:baseNeg,pose_extra:'',family_extra:'',matched_tags:[]};
}

// Workflow 09 has a shared green prompt and a different yellow prompt per shot.
function resetStoryShot(){
  storyDraft.edits={};
  storyDraft.props={};
  storyDraft.wan={};
  const fl=lastData?.first_last;
  storyDraft.shot=fl&&!fl.first?.prompt&&fl.last?.prompt?'last':'first';
}

function switchShot(key){
  storyDraft.shot=key;
  renderOut();
}

function editStory(field){
  const value=field.value, key=field.id;
  if(key==='yellow')storyDraft.edits[storyDraft.shot]=value;
  else storyDraft[key]=value;
  $('copy-'+key).disabled=!value.trim();
  updateStoryNotes();
}

function storyText(key){
  if(key==='red')return $('red').textContent.trim();
  const value=$(key).value.trim();
  if(key!=='yellow'||!value)return value;
  const props=$('props').value.replace(/^[,，\s]+|[,，\s]+$/g,'');
  return props?value.replace(/[,，\s]+$/,'')+', '+props:value;
}

function updateStoryNotes(){
  $('greenNote').textContent=/\[[^\]]+\]/.test($('green').value)
    ?'请替换绿框里的模板占位词，或在上方选择已保存的人物与场景。':'';
  const action=storyText('yellow').toLowerCase();
  $('copy-static').disabled=!action;
  $('copy-combined').disabled=!action||!$('scenePrompt').value.trim();
  $('copy-sdxl').disabled=!action;
  studio.update();
  const adopt=$('wdAdopt');
  if(adopt){
    const used=action.includes(sourceFor(storyDraft.shot).wd14.suggestion.toLowerCase());
    adopt.disabled=used||!action;
    adopt.textContent=used?'已采用':'采用建议';
  }
  const conflicts=['standing','kneeling','legs crossed','legs closed','knees together'].filter(
    word=>action.includes(word)&&storyDefaults.negative.includes(word));
  $('conflict').textContent=conflicts.length?'09 红框原词排除了本镜头中的 '+conflicts.join(', ')+'，请核对后再贴。':'';
}

function adoptProps(){
  const field=$('props');
  const typed=field.value.replace(/[,，\s]+$/,'');
  field.value=[typed,sourceFor(storyDraft.shot).wd14.suggestion].filter(Boolean).join(', ');
  field.dispatchEvent(new Event('input'));
}

function wdSuggestion(info,key=''){
  if(!info)return '';
  const labels={holding_pen:'握笔',holding_pencil:'握铅笔',writing:'写字',paper:'纸张',
    chair:'椅子',desk:'书桌',looking_down:'向下看',from_side:'侧视',profile:'侧脸',
    table:'桌子',pen:'笔',pencil:'铅笔',sitting:'坐姿'};
  const evidence=Object.entries(info.scores).filter(([k])=>!(k==='table'&&info.scores.desk))
    .map(([k,v])=>esc(labels[k]||k)+' '+v.toFixed(2)).join(' · ');
  const handler=key?`adoptWan('${key}')`:'adoptProps()';
  const content=info.suggestion
    ? `<code>${esc(info.suggestion)}</code><button id="wdAdopt${key}" onclick="${handler}">采用建议</button>`
    : '没有达到阈值的新增补词';
  return `<div class="wd-result"><div class="row"><b>WD14</b>${content}</div><small>${evidence}</small></div>`;
}

function storyNode(key,title,number,label,text,{before='',after='',placeholder='',reset=''}={}){
  const value=text||'';
  const content=key==='red'
    ? `<pre id="red">${esc(value)}</pre>`
    : `<textarea id="${key}" aria-label="${label}内容" rows="${key==='yellow'?4:3}" placeholder="${placeholder}" oninput="editStory(this)">${esc(value)}</textarea>`;
  const resetBtn=reset?`<button onclick="storyDraft['${key}']=null;renderOut()">${reset}</button>`:'';
  return `<section class="node09 ${key}">
    <div class="sec-head"><b>${title}</b><span class="target">#${number}</span>${resetBtn}
      <button class="primary" id="copy-${key}" ${value.trim()?'':'disabled'} onclick="copyText(storyText('${key}'),this)">复制${label}</button>
    </div>
    <div class="nodeBody">${before}${content}${after}</div>
  </section>`;
}

function sourceFor(shot){
  return lastKind==='video'?lastData?.first_last?.[shot]:lastData;
}

function imageAction(source,fmt){
  if(!source||source.status==='failed')return '';
  return source.action_prompts?.[fmt]||source.prompt||'';
}

function withoutSlot(text){
  return text.replace(/(?:,\s*)?\[clothing details\]\s*$/i,'').trim();
}

// The 09 yellow node excludes clothing. Other stills keep the original placeholder.
function stillText(fmt){
  const current=sourceFor(storyDraft.shot);
  const raw=imageAction(current,fmt);
  const base=storyDraft.edits[storyDraft.shot]??withoutSlot(raw);
  const extra=$('props').value.replace(/^[,，\s]+|[,，\s]+$/g,'');
  if(!base.trim())return '';
  if(base.trim()===withoutSlot(raw)&&!extra)return raw;
  return [withoutSlot(base).replace(/[,，\s]+$/,''),extra,/\[clothing details\]\s*$/i.test(raw)?'[clothing details]':''].filter(Boolean).join(', ');
}

function copyStill(fmt,btn,scene=false){
  const value=stillText(fmt);
  if(value)copyText(scene?value+', '+$('scenePrompt').value.trim():value,btn);
}

function templateButtons(charTxt,sceneTxt){
  return `<button ${charTxt?'':'disabled'} onclick="copyText($('charPrompt').value.trim(),this)">复制外貌框</button>
    <button ${sceneTxt?'':'disabled'} onclick="copyText($('scenePrompt').value.trim(),this)">复制场景词</button>`;
}

function negativeBox(neg,title,id='s4'){
  const extra=neg.pose_extra?`<button class="g" onclick="copyText($('${id}p').textContent,this)">仅复制姿势防错词（贴橙框）</button>`:'';
  return `<section class="sec c4">
    <div class="sec-head"><b>${title}</b><div><button onclick="copyText($('${id}').textContent,this)" ${neg.full?'':'disabled'}>复制完整负面词</button>${extra}</div></div>
    <pre id="${id}">${esc(neg.full)}</pre>
    ${neg.pose_extra?`<div class="hint">姿势防错词　<span id="${id}p">${esc(neg.pose_extra)}</span></div>`:''}
    ${neg.family_extra?`<div class="hint">模型附加词　${esc(neg.family_extra)}</div>`:''}
  </section>`;
}

function renderImage(charTxt,sceneTxt,neg){
  const merged=[charTxt,sceneTxt].map(s=>s.replace(/^[,\s，]+|[,\s，]+$/g,'')).filter(Boolean).join(', ');
  if(storyDraft.template!==merged){
    storyDraft.template=merged;
    storyDraft.green=null;
  }
  const green=storyDraft.green??merged;
  const blue=storyDraft.blue??storyDefaults.quality;
  const fl=lastKind==='video'?lastData?.first_last:null;
  const shot=storyDraft.shot;
  const current=sourceFor(shot);
  const action=withoutSlot(imageAction(current,'anima'));
  const yellow=storyDraft.edits[shot]??action;
  let before='',after=`<label for="props">道具/家具在此补，如 holding pen writing at desk</label>
    <input type="text" id="props" autocomplete="off" placeholder="可留空，复制黄框时追加到动作末尾"
      oninput="storyDraft.props[storyDraft.shot]=this.value;updateStoryNotes()">`;
  if(action)after+=wdSuggestion(current.wd14);
  after+=`<div class="tools"><small>文生图 · 保留服装占位符</small>
    <button id="copy-static" onclick="copyStill('anima',this)">06/07 · 复制动作框</button>
    <button id="copy-combined" onclick="copyStill('anima',this,true)">06/07 · 合并复制 动作+场景</button>
    <button id="copy-sdxl" onclick="copyStill('sdxl',this)">SDXL · 复制动作框</button></div>`;
  if(fl){
    before='<div class="controls">'+[['first','前段 · 首帧'],['last','后段 · 尾帧']].map(([key,label])=>
      `<button aria-pressed="${shot===key}" onclick="switchShot('${key}')">${label}${fl[key]?' '+fl[key].t+'s':''}</button>`
    ).join('')+'</div>';
  }
  if(current?.fallback_note)before+=`<div class="note">${esc(current.fallback_note)}</div>`;
  if(lastData&&!action){
    const failed=current?.failed||fl?.failed||lastData.failed||[];
    before+=`<div class="fail">${esc(failed.map(f=>f.reason).join(' · ')||'未识别到有效动作，本格留空。')}</div>`;
  }
  if(current?.warnings?.length||current?.preview){
    after+=(current.warnings||[]).map(w=>`<div class="note">${esc(w)}</div>`).join('');
    after+='<details><summary>查看骨架与识别说明</summary>';
    if(current.preview)after+=`<img class="prev" alt="本分镜骨架预览" src="data:image/png;base64,${current.preview}">`;
    after+='</details>';
  }
  const templateTools=`<div class="tools"><small>文生图 · 分开复制上方人物与场景模板</small>${templateButtons(charTxt,sceneTxt)}</div>
    <div class="note" id="greenNote"></div>`;
  let redNote='<div class="note" id="conflict"></div>';
  if(neg.pose_extra)redNote+=`<details><summary>可选排除词 · 单独贴橙框</summary><pre id="storyExtra">${esc(neg.pose_extra)}</pre><button onclick="copyText($('storyExtra').textContent,this)">复制橙框排除词</button></details>`;
  const sd=currentNegInfo('sdxl');
  const sameNeg=sd.full===neg.full;
  $('out').innerHTML=
    storyNode('green','09 图生图 · 人物外貌、衣服与场景',30,'绿框',green,
              {placeholder:'填写固定外貌、服装、场景与光线',reset:'按模板还原',after:templateTools})+
    storyNode('yellow','09 · 分镜动作',31,'黄框',yellow,
              {placeholder:'识别后显示动作，也可以直接填写。',before,after})+
    storyNode('blue','09 · 画质与光影',32,'蓝框',blue,{reset:'还原 09 原词'})+
    storyNode('red','09 · 固定负面词',34,'红框',storyDefaults.negative,{after:redNote})+
    negativeBox(neg,sameNeg?'06/07 · SDXL　完整负面词':'06/07 · 完整负面词')+
    (sameNeg?'':negativeBox(sd,'SDXL · 完整负面词','sdNeg'));
  $('props').value=storyDraft.props[shot]||'';
  updateStoryNotes();
}

function wanAddition(source){
  const phrases=source?.wd14?.suggestion?.split(', ')||[];
  const action=phrases.length&&/^(holding |writing\b)/.test(phrases[0])?phrases.shift():'';
  const objects=phrases.map(p=>p==='paper'?'paper':'a '+p);
  return [action?'The character is '+action+'.':'',objects.length?'The scene includes '+objects.join(' and ')+'.':''].filter(Boolean).join(' ');
}

function updateWanButtons(key){
  const text=$('wan-'+key).value;
  $('copy-wan-'+key).disabled=!text.trim();
  const btn=$('wdAdopt'+key);
  if(btn){
    const used=text.includes(wanAddition(sourceFor(key)));
    btn.disabled=used||!text.trim();
    btn.textContent=used?'已采用':'采用建议';
  }
}

function editWan(key){
  storyDraft.wan[key]=$('wan-'+key).value;
  updateWanButtons(key);
}

function adoptWan(key){
  const field=$('wan-'+key);
  field.value=field.value.trim()+' '+wanAddition(sourceFor(key));
  editWan(key);
}

function videoAction(key,title,tagId){
  const source=sourceFor(key);
  const raw=imageAction(source,'anima');
  const label=key==='first'?'首帧':'尾帧';
  const sentence=source?.action_prompts?.wan;
  const when=tagId&&source?` · ${source.t}s · 第 ${source.frame_idx} 帧（从 0 计）`:'';
  let body='';
  if(source?.fallback_note)body+=`<div class="warn">${esc(source.fallback_note)}</div>`;
  if(!source||source.status==='failed'||!sentence){
    const failed=source?.failed||lastData?.first_last?.failed||lastData?.failed||[];
    body+=`<div class="fail">${esc(failed.map(f=>f.reason).join(' · ')||'未识别到可用动作，已留空。')}</div>`;
  }else{
    const alreadyAdopted=source.wd14?.suggestion&&storyDraft.props[key]?.includes(source.wd14.suggestion);
    const text=storyDraft.wan[key]??(sentence+(alreadyAdopted?' '+wanAddition(source):''));
    body+=`<textarea rows="3" id="wan-${key}" aria-label="${title}" oninput="editWan('${key}')">${esc(text)}</textarea>`;
    body+=wdSuggestion(source.wd14,key);
    if(tagId&&raw){
      body+=`<div class="tools"><small>原始静态标签 · 保留图片权重</small>
        <button onclick="copyText($('${tagId}').textContent,this)">复制${label}动作框</button></div>
        <details><summary>查看${label}标签</summary><pre id="${tagId}">${esc(raw)}</pre></details>`;
    }
    for(const w of source.warnings||[])body+=`<div class="note">${esc(w)}</div>`;
    if(source.preview)body+=`<details><summary>查看骨架</summary><img class="prev" alt="骨架预览" src="data:image/png;base64,${source.preview}"></details>`;
  }
  const btn=source?.status!=='failed'&&sentence
    ? `<button class="primary" id="copy-wan-${key}" onclick="copyText($('wan-${key}').value.trim(),this)">${tagId?'复制'+label+' Wan 句':'复制动作框'}</button>`:'';
  return `<section class="node09 video-action"><div class="sec-head"><b>${title}${when}</b>${btn}</div><div class="nodeBody">${body}</div></section>`;
}

function renderVideo(charTxt,sceneTxt,neg){
  let h='';
  if(!lastData){
    h='<p class="hint">输入动作或选择首图生成 08 动作句。选择视频可提取首尾帧和 10 过渡句。</p>';
  }else if(lastKind==='video'){
    const fl=lastData.first_last||{};
    h=videoAction('first','首帧动作','v1')+videoAction('last','尾帧动作','v2');
    const transition=fl.transition_prompt;
    h+=`<section class="node09 video-action"><div class="sec-head"><b>10 双视频衔接 · 过渡句</b>
      ${transition?`<button class="primary" onclick="copyText($('vtr').textContent,this)">复制过程描述</button>`:''}
      </div><div class="nodeBody">
      ${transition?`<pre id="vtr">${esc(transition)}</pre>`:`<div class="fail">${esc((fl.failed||[]).map(f=>f.reason).join(' · ')||'首尾帧不足，无法生成过渡句。')}</div>`}
      <div class="note">这里根据所选视频的首尾骨架描述动作。10 实际连接两段视频时，请按前段末帧和后段首帧核对。</div></div></section>`;
    if(lastData.merged?.length){
      h+=`<details class="reference"><summary>抽帧时间轴 · ${lastData.frames_sampled} 帧</summary>`;
      for(const m of lastData.merged)h+=`<pre>[${m.t_start}s – ${m.t_end}s] ${esc(m.prompt||(m.failed||[]).map(f=>f.reason).join('; '))}</pre>`;
      h+='</details>';
    }
  }else{
    h=videoAction('first','08 图生视频 · Wan 动作句');
  }
  h+=negativeBox(neg,'Wan · 视频负面词');
  h+=`<details class="reference"><summary>人物与场景模板 · 单独复制</summary>
    <p class="hint">图生视频已有首图，动作句中无需重复人物外貌和场景。</p>
    ${templateButtons(charTxt,sceneTxt)}
    <pre id="s1">${esc(charTxt)}</pre><pre id="s3">${esc(sceneTxt)}</pre></details>`;
  $('out').innerHTML=h;
  for(const key of ['first','last']){
    if($('wan-'+key))updateWanButtons(key);
  }
}

function renderOut(){
  if(!storyDefaults)return;
  const charTxt=$('charPrompt').value.trim(), sceneTxt=$('scenePrompt').value.trim();
  if(mode==='image')renderImage(charTxt,sceneTxt,currentNegInfo());
  else renderVideo(charTxt,sceneTxt,currentNegInfo());
}

async function goFile(draw=false){
  const f=$('f').files[0]; if(!f){$('st').innerText='请先选择图片或视频';return}
  const kind=studio.fileType(f);
  if(!studio.begin(kind,draw))return;
  $('textStatus').innerText='';
  $('st').innerText='识别中（CPU，0 显存）…';
  const exp=$('two').checked?'&expect_people=2':'';
  const wd=!exp&&$('wd14').checked?'&wd14=1':'';
  const url='/api/'+kind+'?weight='+encodeURIComponent($('w').value)+'&family='+encodeURIComponent(family)+exp+wd
    +(kind==='video'?'&name=video'+(f.name.match(/\.[a-z0-9]{2,5}$/i)?.[0]||'.mp4'):'');
  try{
    const r=await fetch(url,{method:'POST',body:await f.arrayBuffer()});
    lastData=await r.json();
  }catch{
    lastData={status:'failed',failed:[{reason:'连接本机工作台失败，请重新打开后重试。'}]};
  }finally{
    $('st').innerText='';
  }
  lastKind=kind;
  resetStoryShot();
  $('outMeta').innerText=`来源：${f.name} · 状态：${lastData.status}${lastData.elapsed_s?' · 耗时 '+lastData.elapsed_s+'s':''}`;
  renderOut();
  await studio.recognized(draw);
}

$('t').addEventListener('keydown',event=>{
  if(event.ctrlKey&&event.key==='Enter'&&!event.isComposing){
    event.preventDefault();
    $('textGo').click();
  }
});

async function goText(draw=false){
  const status=$('textStatus');
  if(!$('t').value.trim()){
    status.innerText='请先输入动作描述。';
    $('t').focus();
    return;
  }
  if(!studio.begin('text',draw))return;
  status.innerText='正在调用本地 Ollama，首次加载模型会稍久…';
  try{
    const r=await fetch('/api/text',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:$('t').value,weight:parseFloat($('w').value)||1.3,family})});
    lastData=await r.json();
  }catch{
    lastData={status:'failed',failed:[{reason:'无法连接 ActionPose 本地服务，请重新打开工作台。'}]};
  }
  lastKind='text';
  resetStoryShot();
  status.innerText=lastData.status==='failed'?lastData.failed[0].reason:(mode==='image'?'动作提示词已填入下方黄框。':'Wan 动作句已生成。');
  $('outMeta').innerText='来源：文字描述 · 状态：'+lastData.status;
  renderOut();
  await studio.recognized(draw);
  if(!draw&&mode==='image'&&lastData.status!=='failed')$('yellow').scrollIntoView({block:'nearest'});
}

setMode('image');
studio.check();
loadTemplates();
</script>"""


HTML = HTML.replace("__COMFY_URL__", comfy.HOST)
if not settings.COMFY_ROOT:
    HTML = HTML.replace('<html lang="zh-CN">', '<html lang="zh-CN" data-standalone>')
    HTML = HTML.replace('</style>', '#studio,#textDraw,#fileDraw,#connection,#connect{display:none!important}</style>')
    HTML = HTML.replace('识别与生图', '本机识别').replace("本机识别用 CPU · 生图用 GPU", "识别模式 · CPU")
    HTML = HTML.replace('06 文生图和 09 图生图可直接生成，也可按颜色复制。SDXL 继续使用分段复制。',
                        '图片提示词可按颜色复制。需要直接生图时，请重新运行安装程序接入 ComfyUI。')
    HTML = HTML.replace('只识别后可在下方改词，再用当前提示词生图。', '识别后可在下方编辑和复制提示词。')


def _selected_templates(char_id=None, scene_id=None):
    data = config_store.load_templates()
    chars = data.get("characters", [])
    scenes = data.get("scenes", [])
    c = next((x for x in chars if x.get("id") == char_id), chars[0] if chars else {"id": "", "name": "", "prompt": ""})
    s = next((x for x in scenes if x.get("id") == scene_id), scenes[0] if scenes else {"id": "", "name": "", "prompt": ""})
    return c, s


class H(BaseHTTPRequestHandler):
    def _comfy(self, u, payload=None):
        path = u.path
        try:
            if payload is None:
                if path == "/api/comfy/status":
                    result = comfy.status()
                elif path == "/api/comfy/wardrobe":
                    result = comfy.wardrobe()
                elif path == "/api/comfy/job":
                    result = comfy.job(parse_qs(u.query)["id"][0])
                elif path == "/api/comfy/image":
                    return self._send(200, comfy.image(parse_qs(u.query)["name"][0]), "image/png")
                else:
                    return self._send(404, "{}")
            else:
                if self.headers.get_content_type() != "application/json":
                    return self._send(415, "{}")
                data = json.loads(payload)
                if path == "/api/comfy/generate":
                    result = comfy.generate(data)
                elif path == "/api/comfy/start":
                    result = comfy.start()
                elif path == "/api/comfy/cancel":
                    result = comfy.cancel(data["id"])
                else:
                    return self._send(404, "{}")
            self._send(200, json.dumps(result, ensure_ascii=False))
        except Exception as exc:
            self._send(400, json.dumps({"error": str(exc)}, ensure_ascii=False))

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/api/health":
            self._send(200, json.dumps({"service": "ActionPose", "recognition": "cpu",
                                        "comfy_configured": settings.COMFY_ROOT is not None}))
        elif u.path == "/":
            self._send(200, HTML, "text/html; charset=utf-8")
        elif u.path in ("/studio.js", "/studio.css"):
            ctype = "text/javascript" if u.path.endswith(".js") else "text/css"
            with open(os.path.join(os.path.dirname(__file__), u.path[1:]), encoding="utf-8") as f:
                self._send(200, f.read(), ctype + "; charset=utf-8")
        elif u.path.startswith("/api/comfy/"):
            self._comfy(u)
        elif u.path == "/api/templates":
            tpls = config_store.load_templates()
            rules = config_store.load_negative_rules()
            payload = {
                "characters": tpls["characters"],
                "scenes": tpls["scenes"],
                "base_negative": rules.get("base", config_store.BASE_NEGATIVE),
                "story09": STORY09,
                "examples": [item["prompt"] for items in config_store.DEFAULT_TEMPLATES.values()
                             for item in items if "[" in item["prompt"]],
                "pose_additions": rules.get("pose_additions", {}),
                "family_additions": rules.get("family_additions", {}),
            }
            self._send(200, json.dumps(payload, ensure_ascii=False))
        else:
            self._send(404, "{}")

    def do_DELETE(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        if u.path == "/api/templates":
            try:
                kind = q.get("kind", [""])[0]
                tid = q.get("id", [""])[0]
                data = config_store.delete_template(kind, tid)
                self._send(200, json.dumps({"ok": True, **data}, ensure_ascii=False))
            except Exception as e:
                self._send(400, json.dumps({"error": str(e)}, ensure_ascii=False))
        else:
            self._send(404, "{}")

    def do_POST(self):
        u = urlparse(self.path)
        q = parse_qs(u.query)
        n = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(n)
        if u.path.startswith("/api/comfy/"):
            return self._comfy(u, raw)
        try:
            if u.path == "/api/templates":
                j = json.loads(raw.decode("utf-8"))
                item, data = config_store.upsert_template(j.get("kind"), j)
                self._send(200, json.dumps({"ok": True, "item": item, **data}, ensure_ascii=False))
                return

            weight = float(q.get("weight", ["1.3"])[0])
            family = (q.get("family", ["anima"])[0] or "anima").lower()
            exp = q.get("expect_people", [None])[0]
            expect_people = int(exp) if exp else None
            char_id = q.get("char_id", [None])[0]
            scene_id = q.get("scene_id", [None])[0]

            if u.path == "/api/image":
                self._image(raw, weight, q.get("name", ["image"])[0], expect_people, family, char_id, scene_id,
                            use_wd14=q.get("wd14") == ["1"])
            elif u.path == "/api/video":
                self._video(raw, weight, q.get("name", ["video.mp4"])[0], expect_people, family, char_id, scene_id,
                            use_wd14=q.get("wd14") == ["1"])
            elif u.path == "/api/text":
                import ollama_text
                j = json.loads(raw.decode("utf-8"))
                fam = (j.get("family") or "anima").lower()
                r = ollama_text.text_to_prompt(j["text"], j.get("weight", 1.3), family=fam)
                c, s = _selected_templates()
                r["sections"] = {
                    "appearance": c["prompt"],
                    "action": r.get("action_prompt"),
                    "scene": s["prompt"],
                    "negative": r["negative"],
                }
                self._send(200, json.dumps(r, ensure_ascii=False))
            else:
                self._send(404, "{}")
        except Exception as e:
            self._send(200, json.dumps({
                "status": "failed", "prompt": None, "action_prompt": None,
                "negative": config_store.BASE_NEGATIVE,
                "failed": [{"person": 0, "reason": f"{type(e).__name__}: {e}"}],
                "warnings": [],
            }, ensure_ascii=False))

    def _image(self, raw, weight, name, expect_people=None, family="anima", char_id=None, scene_id=None, use_wd14=False):
        import cv2
        import numpy as np
        import core
        img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            raise ValueError("cannot decode image")
        t = time.time()
        r, kps, scs = core.analyze_image(img, weight, expect_people=expect_people, family=family)
        if use_wd14:
            import wd14
            wd14.add_suggestion(r, img)
        r["elapsed_s"] = round(time.time() - t, 2)
        prev = core.draw_preview(img, kps, scs)
        r["preview"] = base64.b64encode(cv2.imencode(".png", prev)[1].tobytes()).decode()
        pose_tags = r.get("pose_tags", [])
        r["action_prompts"] = {f: core.format_family_action(r, family=f) for f in ("anima", "wan", "sdxl")}
        r["negatives"] = {f: config_store.build_negative(pose_tags, family=f) for f in ("anima", "wan", "sdxl")}
        c, s = _selected_templates(char_id, scene_id)
        r["sections"] = {
            "appearance": c["prompt"],
            "action": r.get("action_prompt"),
            "scene": s["prompt"],
            "negative": r["negative"],
        }
        self._send(200, json.dumps(r, ensure_ascii=False))

    def _video(self, raw, weight, name, expect_people=None, family="wan", char_id=None, scene_id=None, use_wd14=False):
        import cv2
        import core
        ext = os.path.splitext(name)[1] or ".mp4"
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=ext, dir=settings.OUT)
        try:
            tmp.write(raw); tmp.close()
            t = time.time()
            fl = core.analyze_video_first_last(tmp.name, weight=weight, expect_people=expect_people, family=family)
            r = core.analyze_video(tmp.name, every_sec=0.5, max_frames=16, weight=weight, expect_people=expect_people, family=family)
            r["status"] = fl["status"]
            r["family"] = family
            r["pose_tags"] = fl["pose_tags"]
            r["negative"] = fl["negative"]
            r["negative_base"] = fl["negative_base"]
            r["negative_pose_extra"] = fl["negative_pose_extra"]
            r["negative_family_extra"] = fl["negative_family_extra"]
            r["negative_matched_tags"] = fl["negative_matched_tags"]
            r["negatives"] = {f: config_store.build_negative(fl["pose_tags"], family=f) for f in ("anima", "wan", "sdxl")}

            def _ser_ep(ep):
                if not ep:
                    return None
                endpoint = ep["result"]
                if use_wd14:
                    import wd14
                    wd14.add_suggestion(endpoint, ep["img_bgr"])
                prev = core.draw_preview(ep["img_bgr"], ep["kps"], ep["scs"])
                return {
                    "frame_idx": ep["frame_idx"],
                    "t": ep["t"],
                    "fallback_note": ep["fallback_note"],
                    "status": ep["result"]["status"],
                    "prompt": endpoint.get("prompt"),
                    "action_prompts": {f: core.format_family_action(endpoint, family=f) for f in ("anima", "wan", "sdxl")},
                    "wd14": endpoint.get("wd14"),
                    "failed": ep["result"].get("failed", []),
                    "warnings": ep["result"].get("warnings", []),
                    "preview": base64.b64encode(cv2.imencode(".png", prev)[1].tobytes()).decode(),
                }

            r["first_last"] = {
                "status": fl["status"],
                "total_frames": fl["total_frames"],
                "duration_s": fl.get("duration_s", 0),
                "first": _ser_ep(fl["first"]),
                "last": _ser_ep(fl["last"]),
                "transition_prompt": fl["transition_prompt"],
                "failed": fl["failed"],
            }
            r["elapsed_s"] = round(time.time() - t, 2)
            c, s = _selected_templates(char_id, scene_id)
            r["sections"] = {
                "appearance": c["prompt"],
                "action": {
                    "first_frame": r["first_last"]["first"]["prompt"] if r["first_last"]["first"] else None,
                    "last_frame": r["first_last"]["last"]["prompt"] if r["first_last"]["last"] else None,
                    "transition": fl["transition_prompt"],
                },
                "scene": s["prompt"],
                "negative": fl["negative"],
            }
            self._send(200, json.dumps(r, ensure_ascii=False))
        finally:
            try:
                os.remove(tmp.name)
            except OSError:
                pass


def serve(port=settings.PORT):
    os.makedirs(settings.OUT, exist_ok=True)
    config_store.ensure_configs()
    import core
    core.get_engine()  # warm up so the first request is fast
    srv = ThreadingHTTPServer(("localhost", port), H)
    print(f"ActionPose web: http://localhost:{port}  (local only, Ctrl+C to stop)")
    srv.serve_forever()
