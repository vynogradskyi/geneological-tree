const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const dictionaries=Object.fromEntries(['pl','ru','en','uk'].map(l=>[l,JSON.parse(fs.readFileSync(`locales/${l}.json`))]));
for(const lang of ['ru','en','uk'])assert.deepEqual(Object.keys(dictionaries[lang]).sort(),Object.keys(dictionaries.pl).sort());
const context={window:{GENEALOGY_LOCALES:dictionaries},localStorage:{getItem:()=> 'en',setItem(){}},location:{protocol:'file:'},document:{documentElement:{},body:{querySelectorAll:()=>[]},createTreeWalker:()=>({nextNode:()=>null})},NodeFilter:{SHOW_TEXT:4},structuredClone};
vm.createContext(context);vm.runInContext(fs.readFileSync('web/i18n.js','utf8'),context);
(async()=>{
 const I=context.window.GenealogyI18n;await I.ready;
 assert.equal(I.t('Pobierz PDF'),'Download PDF');
 assert.equal(I.translate('z domu Test'),'née Test');
 const raw={id:'person_0001',notes:'tekst polski',firstName:'Approved',Mommy:'person_0002',birthDate:'1989'};
 const state={translations:{en:{people:{person_0001:{source:{notes:raw.notes},values:{notes:'English note',Mommy:'forbidden'}}}}}};
 const localized=I.person(raw,state);
 assert.equal(localized.notes,'English note');assert.equal(localized.Mommy,raw.Mommy);assert.equal(localized.birthDate,raw.birthDate);assert.equal(raw.notes,'tekst polski');
 raw.notes='zmieniono tekst';assert.equal(I.person(raw,state).notes,raw.notes);
 I.setLanguage('ru');assert.equal(I.t('Zapisz'),'Сохранить');
 const sample={...raw,firstName:'Alicja',lastName:'Testowa',maidenName:'Dawna',formerLastNames:['Starsza'],birthPlace:{city:'Miasto'},birthYear:1989};
 const sampleState={translations:{ru:{people:{[sample.id]:{source:{firstName:'Alicja',maidenName:'Dawna',notes:sample.notes},values:{firstName:'Алиса',maidenName:'Прежняя',notes:'Русское примечание'}}}},en:{people:{[sample.id]:{source:{firstName:'Alicja'},values:{firstName:'Alice'}}}}}};
 const before=JSON.stringify(sample);
 for(const [language,expected] of [['pl','Alicja'],['ru','Алиса'],['en','Alice'],['pl','Alicja']]){I.setLanguage(language);assert.equal(I.person(sample,sampleState).firstName,expected);}
 I.setLanguage('ru');
 assert.match(I.searchText(sample,sampleState),/Алиса.*Прежняя/);
 assert.match(I.searchText(sample,sampleState),/Alicja.*Dawna/);
 assert.equal(I.person(sample,sampleState).lastName,'Testowa');
 sampleState.translations.ru.people[sample.id].source.firstName='Outdated';
 assert.equal(I.person(sample,sampleState).firstName,'Alicja');
 assert.equal(JSON.stringify(sample),before);
 I.setLanguage('invalid');assert.equal(I.language,'ru');
 I.setLanguage('pl');assert.equal(I.person(raw,state),raw);
 // Views of the data source (STORY-021): already in the language; the notice and the search read their translation block.
 I.setLanguage('ru');
 const view={viewData:true},card={id:'person_0001',firstName:'Алиса',lastName:'Тестова',maidenName:null,formerLastNames:[],birthPlace:{city:'Город',country:null,region:null},birthYear:1989,
  translation:{pl:{firstName:'Alicja',birthPlace:{city:'Miasto',country:null,region:null}},stale:[],missing:[]}};
 assert.equal(I.person(card,view),card);
 assert.equal(I.hasStale(card,view),false);
 assert.match(I.searchText(card,view),/Alicja/);assert.match(I.searchText(card,view),/Алиса/);assert.match(I.searchText(card,view),/Miasto/);
 assert.equal(I.hasStale({...card,translation:{pl:{},stale:[],missing:['occupation']}},view),true);
 assert.equal(I.hasStale({...card,occupation:'Inżynier',translation:{pl:{},stale:['occupation'],missing:[]}},view),true);
 assert.equal(I.hasStale({...card,occupation:null,translation:{pl:{},stale:['occupation'],missing:[]}},view),false,'a stale field without text is no notice');
 assert.equal(I.hasStale({...card,translation:{pl:{},stale:['firstName'],missing:[]}},view),false,'a stale name is no notice');
 assert.equal(I.hasStale({...card,detailsTranslation:{pl:{},stale:[],missing:['notes']}},view),true,'Details count as well');
 I.setLanguage('pl');assert.equal(I.hasStale({...card,translation:{pl:{},stale:[],missing:['notes']}},view),false);
 console.log('I18n: locale keys, interpolation, shared facts, unchanged originals and stale translation fallback verified.');
})().catch(e=>{console.error(e);process.exitCode=1;});
