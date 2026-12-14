/* Shared module/section documentation links. The docs build validates every target. */
(function(root){
  'use strict';
  const modules=Object.freeze({
    dashboard:'workspace',brand:'brand',drafts:'content',media:'media',pages:'landing-pages',
    research:'research',visibility:'ai-visibility',ads:'advertising',delivery:'delivery',
    crm:'contacts',tracking:'tracking',measurement:'measurement',operations:'monitoring',
    agents:'agents',observability:'operations',ecosystem:'integrations',settings:'settings',
    'ai-agent':'assistant','website-scan':'website-scan'
  });
  const cards=Object.freeze({
    'Connect advertising data':'advertising-data#connect','Verified connections':'advertising-data#health',
    'Campaign performance':'advertising#manager','Campaign plans':'advertising#manager','Content studio':'content#visual-editor','Private creative gallery':'media#gallery',
    'Marketing connectors':'integrations#authorization','Connector results':'integrations#atom-connect','Saved measurement reports':'measurement#saved-reports','Social performance':'delivery#social-performance',
    'Scheduled monitoring':'monitoring#schedule','Monitoring runs':'monitoring#status',
    'Brand context':'brand#save-brand','Create a draft':'content#create-draft','Draft library':'content#review',
    'Generate creative media':'media#generate','Generated assets':'media#failed-jobs',
    'Publish landing pages':'landing-pages#publish','Published releases':'landing-pages#report',
    'Contacts':'contacts#create','All contacts':'contacts#create','Publishing accounts':'delivery#setup',
    'Email journeys':'delivery#email','Schedule a social post':'delivery#social',
    'Delivery plans':'delivery#receipts','Publishing calendar':'delivery#receipts','Delivery receipts':'delivery#receipts','Delivery review queue':'delivery#receipts','Scheduled and completed delivery':'delivery#receipts',
    'Search Console & Analytics':'research#google','Competitor observations':'research#competitors',
    'Market & competitor research':'research#crowther','Saved research':'research#crowther',
    'Record an AI answer':'ai-visibility#record','Import repeated observations':'ai-visibility#record',
    'Run an AI visibility check':'ai-visibility#probe','Observed studies':'ai-visibility#report',
    'Answer evidence':'ai-visibility#report','Build a campaign link':'tracking#build',
    'Record attribution events':'measurement#events','Cross-channel attribution':'measurement#attribution',
    'Binary experiment analysis':'experiments#analysis','Bayesian marketing mix model':'mmm#fit',
    'Constrained budget scenarios':'budget-scenarios#analysis','Advertising controls':'advertising#policy',
    'Preview campaign change':'advertising#preview','Campaign approvals':'advertising#execute',
    'Atom Connect':'integrations#atom-connect','Workspace configuration':'settings#configuration',
    'Create a marketing agent':'agents#builder','Configured agents':'agents#tools',
    'Run history':'agents#runs','Service activity':'operations#service-activity',
    'Workflow outcomes':'operations#outcomes','Operation history':'operations#history',
    'Advertising performance':'advertising-data#sync','Next steps':'quickstart#first-workflow'
  });
  function url(target){
    if(typeof target!=='string'||!target||target==='index')return '/docs/';
    if(!/^[a-z0-9-]+(?:#[a-z0-9-]+)?$/.test(target))return '/docs/';
    const [id,anchor]=target.split('#');
    return '/docs/guides/'+id+'/'+(anchor?'#'+anchor:'');
  }
  function link(target,label,context){
    const a=document.createElement('a');
    a.href=url(target);a.target='_blank';a.rel='noopener noreferrer';a.className='atom-doc-link';
    a.textContent=label||'Learn more';
    if(context)a.setAttribute('aria-label',(label||'Learn more')+' about '+context+' (opens in new tab)');
    return a;
  }
  function cardLink(title){return Object.hasOwn(cards,title)?link(cards[title],'Learn more',title):null;}
  root.AtomDocs=Object.freeze({modules,cards,url,link,cardLink});
  if(typeof document!=='undefined'){
    // Keep only a known module during sign-in (including SSO redirects).
    let pending=null;
    try{
      const m=new URLSearchParams(location.search).get('module');
      if(m&&Object.hasOwn(modules,m)){pending=m;sessionStorage.setItem('atom_doc_module',m);}
      else pending=sessionStorage.getItem('atom_doc_module');
    }catch(_){}
    document.addEventListener('atom:session',()=>{
      if(!root.AtomState?.apiConnected||!pending||!Object.hasOwn(modules,pending))return;
      const key=pending;pending=null;
      try{sessionStorage.removeItem('atom_doc_module');const u=new URL(location.href);u.searchParams.delete('module');history.replaceState(null,'',u.pathname+u.search+u.hash);}catch(_){}
      if(['dashboard','ai-agent','website-scan'].includes(key))root.showPage(key);
      else root.AtomGrowthSelect(key);
    });
  }
})(typeof window==='undefined'?globalThis:window);
