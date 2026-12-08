// The pure part of the tab «Rodzinne historie» (STORY-036): the address #stories[?people=ID1,ID2] and the clean filter.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const context={window:{},document:{},URLSearchParams};
vm.createContext(context);vm.runInContext(fs.readFileSync('web/stories-tab.js','utf8'),context);
const tab=context.window.GenealogyStoriesTab;
const same=(actual,expected,message)=>assert.equal(JSON.stringify(actual),JSON.stringify(expected),message);  // the objects come from another realm
same(tab.parseHash('#stories'),{people:[]});
same(tab.parseHash('#stories?people=person_0001,person_0002'),{people:['person_0001','person_0002']});
same(tab.parseHash('#stories?people=person_0001,UNKNOWN,person_0001,,x y,person_0003'),{people:['person_0001','person_0003']});  // not an id: dropped; duplicates once
same(tab.parseHash('#stories?people='),{people:[]});
same(tab.parseHash('#stories?other=1'),{people:[]});
for(const hash of ['','#','#tree','#storiesx','#stories2?people=person_0001','stories','#/stories','#STORIES'])assert.equal(tab.parseHash(hash),null,hash);
assert.equal(tab.formatHash([]),'#stories');
assert.equal(tab.formatHash(['person_0001','person_0002']),'#stories?people=person_0001,person_0002');
const known=new Set(['person_0001','person_0002','person_0003']);
same(tab.sanitize(['person_0002','person_0099','person_0002','person_0001'],id=>known.has(id)),['person_0002','person_0001']);
const many=Array.from({length:14},(_,index)=>`person_${String(index+1).padStart(4,'0')}`);
assert.equal(tab.sanitize(many,()=>true).length,10);assert.equal(tab.MAX_FILTER,10);
same(tab.sanitize([null,5,{},'person_0001'],()=>true),['person_0001']);
// the address survives its own round trip
same(tab.parseHash(tab.formatHash(['person_0003','person_0001'])),{people:['person_0003','person_0001']});
console.log('Stories tab: the address, the clean filter and its limit verified.');
