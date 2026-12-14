/* Set the shared Crowther theme before the first paint. */
(function(){
  try{
    const saved=localStorage.getItem('atom_theme');
    if(saved==='dark'||saved==='light')document.documentElement.dataset.theme=saved;
    else if(matchMedia('(prefers-color-scheme: dark)').matches)document.documentElement.dataset.theme='dark';
  }catch(_){}
})();
