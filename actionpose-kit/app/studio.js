// The original file stays in this tab. Only 09 needs a local ComfyUI input.
const studio = {
  examples: [], busy: false, id: '', url: '', selected: '', fields: null,
  wearByMode: {standard:'workflow', '2k':'workflow', replace:'keep'},
  fileType(f) {
    return f && (f.type.startsWith('video') || /\.(mp4|mov|mkv|webm|avi)$/i.test(f.name)) ? 'video' : 'image';
  },
  async api(path, body) {
    const opts = body ? {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)} : {};
    const r = await fetch('/api/comfy/'+path, opts);
    const result = await r.json();
    if (!r.ok) throw Error(result.error || '请求失败，请检查本机服务。');
    return result;
  },
  async check() {
    if (document.documentElement.hasAttribute("data-standalone")) return false;
    const s = await this.api('status').catch(()=>({online:false}));
    $('connection').textContent = s.online ? 'ComfyUI 已连接'+(s.remaining?' · 队列 '+s.remaining:'') : 'ComfyUI 未连接';
    $('connection').classList.toggle('offline', !s.online);
    $('connect').hidden = s.online;
    return s.online;
  },
  async connect() {
    $('connect').disabled=true;
    $('connect').textContent='启动中…';
    try {
      await this.api('start',{});
      for (let i=0;i<60;i++) {
        await new Promise(r=>setTimeout(r,1500));
        if (await this.check()) {
          if ($('wear').value==='design') this.loadWardrobe();
          return true;
        }
      }
      throw Error('ComfyUI 还没就绪，请检查本机服务及配置的端口。');
    } catch (e) {
      this.note(e.message,'error');
      return false;
    } finally {
      $('connect').disabled=false;
      $('connect').textContent='启动 ComfyUI';
    }
  },
  note(text,kind='') {
    $('jobStatus').textContent=text;
    $('jobStatus').className=kind;
  },
  clearResult(hint='识别并生图后自动显示') {
    $('resultImage').hidden=$('saveImage').hidden=$('sent').hidden=true;
    $('resultImage').removeAttribute('src');
    $('resultLink').removeAttribute('href');
    $('resultSize').textContent=$('elapsed').textContent='';
    $('resultHint').textContent=hint;
    $('resultHint').hidden=false;
    this.note('');
  },
  preview(type) {
    const file=$('f').files[0], img=$('sourceImage'), caption=$('sourceHint');
    if (this.url) URL.revokeObjectURL(this.url);
    this.url='';
    img.hidden=true;
    img.removeAttribute('src');
    $('sourceLink').removeAttribute('href');
    $('sourceSize').textContent='';
    $('sourceTitle').textContent=type==='text'?'动作描述':'原图';
    $('comparison').classList.remove('portrait');
    $('comparison').classList.toggle('empty',type!=='text'&&!file);
    caption.hidden=false;
    caption.classList.toggle('text-prompt',type==='text');
    caption.textContent=type==='text'?$('t').value.trim():'选择图片后在这里预览';
    if (!file || type!=='image') return;
    this.url=URL.createObjectURL(file);
    img.onload=()=>{
      $('sourceSize').textContent=img.naturalWidth+' × '+img.naturalHeight;
      $('comparison').classList.toggle('portrait',img.naturalHeight>img.naturalWidth);
      caption.hidden=true;
      img.hidden=false;
    };
    img.onerror=()=>{caption.textContent='浏览器无法预览此图片，请换用 PNG 或 JPG。'};
    $('sourceLink').href=img.src=this.url;
  },
  selectFile() {
    const file=$('f').files[0];
    lastData=null;
    lastKind='none';
    resetStoryShot();
    $('st').textContent=$('outMeta').textContent='';
    this.clearResult();
    this.preview(this.fileType(file));
    this.configure();
    renderOut();
  },
  configure() {
    const target=$('workflow').value, swap=target==='replace', story=target==='story';
    const video=mode==='video', clip=this.fileType($('f').files[0])==='video';
    $('studio').hidden=video||clip&&lastKind!=='text';
    $('textDraw').hidden=video;
    $('fileDraw').hidden=video||clip;
    $('fileGo').textContent=video||clip?'开始识别':'只识别';
    $('replacement').hidden=!swap;
    $('ratioOption').hidden=!story;
    $('strength').hidden=!story;
    const wear=$('wear');
    wear.hidden=story;
    wear.options[0].hidden=!swap;
    if (target!==this.selected) {
      wear.value=this.wearByMode[target]||'workflow';
      this.selected=target;
    } else if (!story) {
      if (swap) this.wearByMode.replace=wear.value;
      else this.wearByMode.standard=this.wearByMode['2k']=wear.value;
    }
    $('wardrobe').hidden=story||wear.value!=='design';
    if (!$('wardrobe').hidden) this.loadWardrobe();
    const help={
      story:'想保留动作选「贴近原图」，要拍下一幕可调大变化并改写黄框。未填写的模板占位会自动略过。',
      replace:'自动定位人物，尽量保留原图的手势、视线与场景。可单独指定发色、衣服和左右袖长。',
      standard:'用识别出的动作、人物与场景词生成新图，原图仅供对照。标准画幅 1024 × 1536。',
      '2k':'用当前提示词生成新图并执行二次精修，原图仅供对照。成品 1344 × 2016。'
    };
    $('workflowHelp').textContent=help[target];
    this.update();
  },
  async loadWardrobe() {
    if (this.fields) return;
    $('clothes').textContent='正在读取服装选项…';
    try {
      const {fields}=await this.api('wardrobe');
      this.fields=fields;
      const labels=fields.map(field=>{
        const label=document.createElement('label');
        label.textContent=field.name;
        const input=document.createElement(field.options?'select':'input');
        if (field.options) {
          for (const v of field.options) input.add(new Option(v,v));
        } else {
          input.type='text';
          input.placeholder='如 small embroidered stars on the cuffs';
        }
        input.id='wear-'+field.key;
        input.value=field.value;
        label.append(input);
        return label;
      });
      $('clothes').replaceChildren(...labels);
    } catch(e) {
      $('clothes').textContent=e.message;
    }
  },
  update() {
    if (!$('yellow') || mode!=='image') return;
    const needImage=['story','replace'].includes($('workflow').value);
    $('draw').disabled=this.busy || !storyText('yellow') ||
      (needImage && (lastKind!=='image'||!$('f').files[0])) || lastData?.status==='failed';
    $('draw').textContent=$('resultImage').hidden?'用当前提示词生图':'再生成一张';
  },
  lock(active) {
    this.busy=active;
    for (const id of ['fileGo','fileDraw','textGo','textDraw','workflow','strength','wear','f','mode-image','mode-video','follow','two']) {
      $(id).disabled=active;
    }
    $('wd14').disabled=active||$('two').checked;
    this.update();
  },
  trimExample(text) {
    for (const example of this.examples) text=text.replace(example,'');
    return text.replace(/\[clothing details\]/ig,'').replace(/^[，,\s]+|[，,\s]+$/g,'');
  },
  character() {
    const target=$('workflow').value;
    if (target==='replace' && $('swapWho').value.trim()) return $('swapWho').value.trim();
    if (storyDraft.green!==null || target==='story') return this.trimExample(storyText('green'));
    return this.trimExample($('charPrompt').value);
  },
  begin(kind, direct) {
    if (this.busy) return false;
    if (kind==='text' && mode==='image' && ['story','replace'].includes($('workflow').value)) {
      $('workflow').value='standard';
    }
    if (kind==='image'&&direct&&$('workflow').value==='replace'&&!this.character()) {
      this.note('请先填写新人物，或选择人物模板。','error');
      $('swapWho').focus();
      return false;
    }
    this.lock(true);
    this.clearResult(direct?'正在识别动作…':'识别后，可直接用下方提示词生图');
    this.preview(kind);
    this.configure();
    return true;
  },
  async recognized(direct) {
    this.lock(false);
    if (mode!=='image' || lastKind==='video') return;
    if (document.documentElement.hasAttribute("data-standalone")) return;
    $('studio').hidden=false;
    if (lastData.status==='failed'||!storyText('yellow')) {
      $('resultHint').textContent='未提交生图';
      this.note(lastData.failed?.[0]?.reason || '没有识别到有效动作，请换张图片。','error');
      return;
    }
    if (!direct || lastData.status==='partial') {
      $('resultHint').textContent='确认提示词后，点击「用当前提示词生图」';
      this.note(lastData.status==='partial'?'部分人物未识别，请先核对黄框。':'提示词已生成，可直接编辑。');
      return;
    }
    if ($('wdAdopt')&&!$('wdAdopt').disabled) adoptProps();
    await this.generate();
  },
  async encode(file) {
    return new Promise((resolve,reject)=>{
      const reader=new FileReader();
      reader.onload=()=>resolve(reader.result.split(',')[1]);
      reader.onerror=()=>reject(Error('无法读取原图，请重新选择。'));
      reader.readAsDataURL(file);
    });
  },
  async generate() {
    if (this.busy||$('draw').disabled||mode!=='image') return;
    const target=$('workflow').value;
    const swap=target==='replace', story=target==='story';
    const payload={
      mode:target, character:this.character(), action:storyText('yellow'),
      extra:currentNegInfo('anima').pose_extra||'', follow:$('follow').checked,
      wear:$('wear').value
    };
    if (swap&&!payload.character) {
      this.note('填入新人物的外貌和发色后再生成。','error');
      $('swapWho').focus();
      return;
    }
    if (swap) {
      // The color guide looks for a separate "hair" tag. Preserve the cut for the sampler.
      payload.character=payload.character.replace(
        /\b(black|white|grey|gray|silver|blonde|blond|golden|gold|amber|orange|ginger|auburn|brown|chestnut|red|pink|purple|violet|lavender|navy|blue|aqua|cyan|teal|green|yellow)((?:[ _-]+(?:long|short|straight|curly|wavy|silky))*)[ _-]+(bob|pixie|lob|wolf|buzz|bowl|shag|layered)[ _-]+(haircut|hairstyle)\b/gi,
        '$1$2 hair, $3 $4');
    }
    if (story) {
      payload.strength=$('strength').value;
      payload.quality=storyText('blue');
    } else if (!swap && storyDraft.green===null) {
      payload.scene=this.trimExample($('scenePrompt').value);
    }
    this.lock(true);
    this.clearResult('正在提交到本机 ComfyUI…');
    $('studio').classList.add('running');
    const src=$('sourceImage');
    $('comparison').classList.remove('empty');
    $('comparison').classList.toggle('portrait',(!story&&!swap)||src.naturalHeight>src.naturalWidth);
    $('comparison').scrollIntoView({block:'center',behavior:'smooth'});
    const start=Date.now(), label=$('workflow').selectedOptions[0].textContent;
    const tick=setInterval(()=>{$('elapsed').textContent=Math.floor((Date.now()-start)/1000)+' 秒'},1000);
    try {
      if (!(await this.check())) {
        this.note('正在启动本机 ComfyUI，首次加载需要一些时间。');
        if ($('connect').disabled) throw Error('ComfyUI 正在启动，就绪后请再点生图。');
        if (!await this.connect()) throw Error($('jobStatus').textContent);
      }
      if (!story&&payload.wear==='design') {
        if (!this.fields) await this.loadWardrobe();
        if (!this.fields) throw Error('没有读到服装选项，请检查服装节点。');
        payload.outfit=Object.fromEntries(this.fields.map(f=>[f.key,$('wear-'+f.key).value]));
      }
      if (story||swap) payload.image=await this.encode($('f').files[0]);
      this.note('正在提交 · '+label);
      const {id}=await this.api('generate',payload);
      this.id=id;
      $('cancelDraw').hidden=false;
      $('cancelDraw').disabled=false;
      $('sentText').textContent=[
        story?label+' · '+$('strength').selectedOptions[0].textContent:label,
        payload.character, payload.action, payload.scene, payload.quality,
        !story?'服装处理　'+$('wear').selectedOptions[0].textContent:'',
        payload.outfit?Object.values(payload.outfit).filter(v=>v&&v!=='不指定').join(' · '):'',
        !swap&&payload.extra?'补充负面词　'+payload.extra:'',
        '固定负面词沿用所选工作流'
      ].filter(Boolean).join('\n\n');
      $('sent').hidden=false;
      for (;;) {
        const job=await this.api('job?id='+encodeURIComponent(id));
        if (job.status==='completed') {
          const img=$('resultImage');
          img.src=job.url;
          await img.decode();
          $('resultLink').href=$('saveImage').href=job.url;
          $('saveImage').download=job.filename;
          $('saveImage').hidden=img.hidden=false;
          $('resultHint').hidden=true;
          $('resultSize').textContent=img.naturalWidth+' × '+img.naturalHeight;
          if (img.naturalHeight>img.naturalWidth) $('comparison').classList.add('portrait');
          this.note('已生成 · '+label+' · ComfyUI/output/ActionPose/'+job.filename,'done');
          break;
        }
        if (job.status==='cancelled') {
          $('resultHint').textContent='已取消';
          this.note('已取消本次生图，提示词仍可编辑。');
          break;
        }
        if (job.status==='failed') throw Error(job.error||'ComfyUI 生图失败。');
        const msg=job.status==='pending'?'在 ComfyUI 队列中等待':'ComfyUI 正在生图';
        $('resultHint').textContent=msg;
        this.note(label+' · '+msg+'，完成后自动显示');
        await new Promise(r=>setTimeout(r,1500));
      }
    } catch(e) {
      $('resultHint').textContent='暂无生成图';
      this.note(e.message,'error');
    } finally {
      clearInterval(tick);
      $('elapsed').textContent=((Date.now()-start)/1000).toFixed(1)+' 秒';
      this.id='';
      $('studio').classList.remove('running');
      $('cancelDraw').hidden=true;
      this.lock(false);
      this.check();
    }
  },
  async cancel() {
    if (!this.id) return;
    $('cancelDraw').disabled=true;
    try {
      const response=await this.api('cancel',{id:this.id});
      if (response.cancelled) this.note('已请求停止本次任务。');
    } catch(e) {
      this.note(e.message,'error');
      $('cancelDraw').disabled=false;
    }
  }
};
