/* Data access: the local editor server (scripts/editor_server.py) allows saving; everywhere else the tree is read-only. */
window.GenealogyStorage = (() => {
  // Firebase Web SDK, loaded only by the local editor after the switch to Firestore (STORY-024): never on the site.
  const FIREBASE='https://www.gstatic.com/firebasejs/10.12.2/';
  const readonly = seed => ({mode:'readonly', state:structuredClone(seed)});
  async function open(seed) {
    if(location.protocol!=='http:'||!['127.0.0.1','localhost'].includes(location.hostname))return readonly(seed);
    try{
      const response=await fetch('api/state',{signal:AbortSignal.timeout(2500),cache:'no-store'});
      if(!response.ok)return readonly(seed);
      const {state,token,editLocked,platform}=await response.json();
      // editLocked: Firestore is the source of truth (STORY-011); without a sign-in the server refuses saves.
      const storage={mode:'project',state,editLocked:editLocked||null,platform:platform||null,account:null,async save(request){
        const headers={'Content-Type':'application/json','X-Editor-Token':token};
        if(this.account)headers.Authorization='Bearer '+await this.account.token();
        const response=await fetch('api/person',{method:'POST',headers,body:JSON.stringify(request)});
        const result=await response.json();
        if(response.status===423)this.editLocked=result.editLocked||{message:result.error};
        if(!response.ok)throw Error(result.error||'Nie udało się zapisać.');
        // Firestore: saved, but the fresh records could not be read; a second save would only conflict (STORY-024).
        if(result.saved&&!result.state)throw Object.assign(Error(result.error),{saved:true});
        this.state=result.state;return this.state;
      }};
      if(platform?.firebase)Object.assign(storage,firestoreSession(storage,platform,token));
      return storage;
    }catch(error){console.info('Tylko podgląd:',error.message);return readonly(seed);}
  }
  /* Google sign-in through the Firebase Web app of the platform; only on localhost (Firebase authorized domain).
     The ID token goes to the local server, which forwards it to the platform API: the API alone checks the rights. */
  function firestoreSession(storage,platform,token){
    let auth=null,sdk=null,listener=()=>{},attempt=0,loaded=null,pending=null;  // uid whose records are shown / loading
    const localhost=location.hostname==='localhost';
    async function load(){
      if(auth)return auth;
      const [app,authModule]=await Promise.all([import(FIREBASE+'firebase-app.js'),import(FIREBASE+'firebase-auth.js')]);
      sdk=authModule;auth=sdk.getAuth(app.initializeApp(platform.firebase,'family-tree-editor'));
      if(platform.authEmulator)sdk.connectAuthEmulator(auth,platform.authEmulator,{disableWarnings:true});
      return auth;
    }
    async function source(user){
      let response,result;
      try{  // the local editor server is gone or answered no JSON: a translated message, not «Failed to fetch»
        response=await fetch('api/platform/source',{cache:'no-store',headers:{'X-Editor-Token':token,Authorization:'Bearer '+await user.getIdToken()}});
        result=await response.json();
      }catch{throw Error(platform.loadNetwork);}
      if(!response.ok)throw Error(result.error||'Nie udało się wczytać danych z bazy.');
      return result.state;
    }
    /* One load per signed-in account: a repeated auth event of the same user does not fetch and redraw again, and the
       answer of an older attempt (sign-out or another account meanwhile) is dropped. */
    async function changed(user){
      storage.signedIn=!!user;storage.email=user?.email||'';
      if(user&&(pending===user.uid||loaded===user.uid&&storage.account))return;
      const current=++attempt;
      if(!user){loaded=pending=null;storage.account=null;storage.editLocked={message:platform.signIn};listener({signedIn:false});return;}
      pending=user.uid;listener({signedIn:true,loading:true});
      try{
        const state=await source(user);
        if(current!==attempt)return;
        pending=null;loaded=user.uid;storage.state=state;storage.editLocked=null;storage.account={email:user.email||'',token:()=>user.getIdToken()};
        listener({signedIn:true,state});
      }catch(error){
        if(current!==attempt)return;
        pending=null;storage.account=null;storage.editLocked={message:error.message};listener({signedIn:true,error:error.message});
      }
    }
    return {
      localhost,
      onAccount(callback){
        listener=callback;
        if(!localhost)return;
        load().then(a=>sdk.onAuthStateChanged(a,changed)).catch(error=>listener({signedIn:false,error:'Nie udało się wczytać logowania Google: '+error.message}));
      },
      async signIn(){const a=await load();await sdk.signInWithPopup(a,new sdk.GoogleAuthProvider());},
      async signOut(){if(auth)await sdk.signOut(auth);}
    };
  }
  // Decodes the chosen file before upload so the form can reject broken or oversized images early.
  async function checkPhoto(dataUrl) {
    const image=new Image();image.src=dataUrl;await image.decode();
    if(image.naturalWidth*image.naturalHeight>65000000)throw Error('Zdjęcie jest zbyt duże; wybierz wersję do 65 megapikseli.');
  }
  return {open,checkPhoto};
})();
