/* One canonical tree; translated text never changes IDs, dates or family links. */
window.GenealogyI18n = (() => {
  const languages=['pl','ru','en','uk'];
  const fields=['firstName','lastName','maidenName','patronymic','formerLastNames','title','occupation','notes','deathCircumstances','birthDateNote','deathDateNote','birthPlace','deathPlace'];
  let language='pl', dictionaries=window.GENEALOGY_LOCALES||{};
  const shared=window.GenealogyLanguage;  // the address, else the saved choice, else pl (web/language-url.js, STORY-043)
  if(shared)language=shared.current;
  else try {const saved=localStorage.getItem('genealogy-language');if(languages.includes(saved))language=saved;} catch {}  // this file alone (tests)
  const templates=new Map(), originals=new WeakMap();
  const escape=value=>value.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
  function t(source, values={}) {
    let value=dictionaries[language]?.[source]??dictionaries.pl?.[source]??source;
    return value.replace(/\{(\w+)\}/g,(match,key)=>Object.hasOwn(values,key)?String(values[key]):match);
  }
  function translate(text) {
    const trimmed=text.trim();if(!trimmed)return text;
    let value=t(trimmed);
    if(value===trimmed&&!Object.hasOwn(dictionaries.pl||{},trimmed)){
      for(const [source,pattern] of templates){const match=trimmed.match(pattern.regex);if(match){value=t(source,Object.fromEntries(pattern.keys.map((key,i)=>[key,t(match[i+1])])));break;}}
    }
    return text.slice(0,text.indexOf(trimmed))+value+text.slice(text.indexOf(trimmed)+trimmed.length);
  }
  function dom(root=document.body) {
    const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);let node;
    while((node=walker.nextNode())){
      if(node.parentElement?.closest('script,style,textarea,input,.sources,.node-name,.relative-link,.notes,#author-name,#person-name,#go-root,[data-i18n-ignore]'))continue;
      const previous=originals.get(node),source=previous&&node.textContent===previous.rendered?previous.source:node.textContent;
      const rendered=translate(source);node.textContent=rendered;originals.set(node,{source,rendered});
    }
    for(const element of root.querySelectorAll('[aria-label],[placeholder],[title]'))for(const attr of ['aria-label','placeholder','title']){
      if(!element.hasAttribute(attr))continue;
      const key='i18n'+attr.replace('-',''),value=element.getAttribute(attr),previous=element.dataset[key+'Rendered'];
      const source=value===previous?element.dataset[key+'Source']:value;
      element.dataset[key+'Source']=source;const rendered=translate(source);element.setAttribute(attr,rendered);element.dataset[key+'Rendered']=rendered;
    }
  }
  const hasText=value=>typeof value==='string'?!!value.trim():value&&typeof value==='object'?Object.values(value).some(hasText):false;
  const nameFields=['firstName','lastName','maidenName','patronymic','formerLastNames'];
  function person(raw,state,lang=language) {
    if(state.viewData)return raw;  // the views of the data source are already in the language (web/family-model.js)
    if(lang==='pl')return raw;
    const result=structuredClone(raw),entry=state.translations?.[lang]?.people?.[raw.id];
    if(entry)for(const key of fields)if(Object.hasOwn(entry.values,key)&&JSON.stringify(entry.source[key])===JSON.stringify(raw[key]))result[key]=structuredClone(entry.values[key]);
    return result;
  }
  function hasStale(raw,state){
    if(language==='pl')return false;
    if(state.viewData){  // missing, or translated from an older Polish text (shown in Polish), in the card or in Details
      return [raw.translation,raw.detailsTranslation].some(info=>info&&(info.missing.length>0||info.stale.some(key=>!nameFields.includes(key)&&hasText(raw[key]))));
    }
    const entry=state.translations?.[language]?.people?.[raw.id];
    return fields.some(key=>hasText(raw[key])&&!nameFields.includes(key)&&(!entry||!Object.hasOwn(entry.values,key)||JSON.stringify(entry.source[key])!==JSON.stringify(raw[key])));
  }
  function searchText(raw,state){
    if(state.viewData){  // Polish values of the translated fields are in translation.pl
      const pl=key=>raw.translation?.pl&&Object.hasOwn(raw.translation.pl,key)?raw.translation.pl[key]:raw[key];
      return [pl('firstName'),pl('lastName'),pl('maidenName'),...(pl('formerLastNames')||[]),
        raw.firstName,raw.lastName,raw.maidenName,...raw.formerLastNames,
        ...Object.values(pl('birthPlace')||{}),...Object.values(raw.birthPlace||{}),raw.birthYear].filter(Boolean).join(' ');
    }
    const p=person(raw,state);
    return [raw.firstName,raw.lastName,raw.maidenName,...raw.formerLastNames,
      p.firstName,p.lastName,p.maidenName,...p.formerLastNames,
      ...Object.values(p.birthPlace||{}),p.birthYear].filter(Boolean).join(' ');
  }
  function issue(raw,state) {
    const entry=state.translations?.[language]?.issues?.[raw.id];
    return entry&&entry.source===(raw.question||raw.topic)?entry.value:(raw.question||raw.topic);
  }
  const ready=(async()=>{
    if(location.protocol!=='file:'){
      const results=await Promise.all(languages.map(async lang=>{const response=await fetch(`locales/${lang}.json`);if(!response.ok)throw Error('Missing locale '+lang);return[lang,await response.json()];}));
      dictionaries=Object.fromEntries(results);
    }
    for(const source of Object.keys(dictionaries.pl||{}))if(source.includes('{')){
      const keys=[...source.matchAll(/\{(\w+)\}/g)].map(m=>m[1]);
      templates.set(source,{keys,regex:new RegExp('^'+source.split(/\{\w+\}/).map(escape).join('(.+?)')+'$')});
    }
    document.documentElement.lang=language;dom();
  })();
  function summary(count,generations){const plural=new Intl.PluralRules(language);return `${count} ${t('person.'+plural.select(count))} · ${generations} ${t('generation.'+plural.select(generations))}`;}
  function setLanguage(lang) {
    if(!languages.includes(lang))return;language=lang;document.documentElement.lang=lang;
    try{localStorage.setItem('genealogy-language',lang);}catch{}
    shared?.set(lang);
  }
  return {ready,t,translate,dom,person,issue,hasStale,searchText,summary,fields,setLanguage,get language(){return language;}};
})();
