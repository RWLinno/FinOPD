window.language = localStorage.getItem('finopd-language') || 'zh';
window.t = (en,zh) => window.language === 'zh' ? zh : en;
window.applyLanguage = () => {
  document.documentElement.lang = window.language === 'zh' ? 'zh-CN' : 'en';
  document.querySelectorAll('[data-en]').forEach(e=>{e.innerHTML=e.dataset[window.language] || e.dataset.en});
  document.querySelectorAll('.language').forEach(e=>e.textContent=window.language==='zh'?'EN':'中文');
  window.dispatchEvent(new Event('languagechange'));
};
document.querySelectorAll('.language').forEach(b=>b.addEventListener('click',()=>{
  window.language=window.language==='zh'?'en':'zh'; localStorage.setItem('finopd-language',window.language);window.applyLanguage();
}));
window.applyLanguage();
