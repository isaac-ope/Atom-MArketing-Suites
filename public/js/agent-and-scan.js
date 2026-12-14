/* Website scan and onboarding. The real agent is registered separately. */
(function(){
  let generation=0;
  function node(tag,text,cls){
    const e=document.createElement(tag);
    if(text!==undefined)e.textContent=String(text);
    if(cls)e.className=cls;
    return e;
  }
  async function runWebsiteScan(){
    const input=document.getElementById('scanUrlInput'),host=document.getElementById('scanResultsArea');
    if(!input||!host)return;
    const id=++generation;
    const url=input.value.trim();
    if(!url){host.replaceChildren(node('p','Enter a public website URL.'));return;}
    if(!window.AtomState?.apiConnected){host.replaceChildren(node('p','Sign in before scanning.'));return;}
    host.replaceChildren(node('p','Fetching observable public website evidence...'));
    try{
      const result=await window.AtomAPI.request('/api/scan',{method:'POST',body:JSON.stringify({url})});
      if(id!==generation)return;
      const card=node('div',undefined,'section-card');
      card.append(node('h2','Observed website evidence'),node('p',result.url+' · HTTP '+result.http_status+' · '+result.source));
      for(const check of result.checks){
        const row=node('div',undefined,'insight-card');
        const text=node('div',undefined,'insight-text');
        text.append(node('strong',check.key+' · '+check.state),node('span',check.evidence));
        row.append(text);card.append(row);
      }
      card.append(node('p','No composite score, search ranking, AI visibility or revenue estimate is invented.'));
      host.replaceChildren(card);
    }catch(_){if(id===generation)host.replaceChildren(node('p','Scan unavailable or rejected. No results were fabricated.'));}
  }
  window.runWebsiteScan=runWebsiteScan;
  window.AtomOnboarding={open(){
    if(!window.AtomUI)return;
    window.AtomUI.openModal({title:'Scan your website',confirmLabel:'Run scan',
      bodyHtml:'<label class="field-label">Website URL<input class="field-input" id="obBizUrl" placeholder="https://yourdomain.com"></label>',
      onConfirm:()=>{
        const url=document.getElementById('obBizUrl').value.trim();
        window.showPage?.('website-scan');
        const input=document.getElementById('scanUrlInput');if(input)input.value=url;
        runWebsiteScan();
      }});
  }};
})();
