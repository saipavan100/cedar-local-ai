(() => {
const el = id => document.getElementById(id);
const themes = {
    zoro: ["Zoro","One Piece","Oni Giri","#7aefba","#08634d","Where to, Captain?"],
    luffy: ["Luffy","One Piece","Gum-Gum Pistol","#ff8574","#ac302b","Ready to set sail?"],
    naruto: ["Naruto","Naruto Shippuden","Rasengan","#ffb055","#914316","What's the mission?"],
    goku: ["Goku","Dragon Ball","Kamehameha","#71d9ff","#005c90","Ready to power up?"],
    gojo: ["Gojo","Jujutsu Kaisen","Hollow Purple","#c5a2ff","#7137af","What's next?"]
};
const root = document.documentElement;
const panel = el("crewPanel");
const motion = el("crewMotion");
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
let active = "zoro";
let frame;
let layer, impact;
const portraits = new Map();
const db = new Promise((resolve,reject) => {
    const req = indexedDB.open("cedarPortraits",1);
    req.onupgradeneeded = () => req.result.createObjectStore("art");
    req.onsuccess = () => resolve(req.result);
    req.onerror = () => reject(req.error);
});
async function art(key, value) {
    const handle = await db;
    return new Promise((resolve,reject) => {
        const tx = handle.transaction("art",value===undefined?"readonly":"readwrite");
        const store = tx.objectStore("art");
        const req = value===undefined ? store.get(key) : value===null ? store.delete(key) : store.put(value,key);
        tx.oncomplete = () => resolve(req.result);
        tx.onabort = () => reject(tx.error);
    });
}
function source(key) {
    return key==="zoro" ? "/static/newart.png" : "/static/moreart.png";
}
function place(img,key,url) {
    img.dataset.panel = url.startsWith("blob:") ? "custom" : key;
    img.src = url;
}
function picture(key, blob) {
    const old = portraits.get(key);
    if (old?.startsWith("blob:")) URL.revokeObjectURL(old);
    const url = blob ? URL.createObjectURL(blob) : source(key);
    portraits.set(key,url);
    const thumb = el("pick-"+key).querySelector("img");
    place(thumb,key,url);
    if (active===key) showPortrait();
}
function showPortrait() {
    const img = el("crewArt");
    img.hidden = true;
    img.onload = () => {img.hidden=false; el("crewStatus").textContent="Portraits stay on this device.";};
    img.onerror = () => {img.hidden=true; el("crewStatus").textContent="No local artwork. Choose a JPG, PNG or WebP under 8 MB.";};
    place(img,active,portraits.get(active) || source(active));
}
function select(key) {
    active = key;
    const [title,show,skill,color,deep,heading] = themes[key];
    root.dataset.crew=key;
    root.style.setProperty("--spark",color);
    root.style.setProperty("--deep",deep);
    el("crewRole").textContent=show+" / "+skill;
    el("crewTitle").textContent=title;
    el("crewOpen").textContent="Theme  /  "+title;
    document.querySelector("#welcome h1").textContent=heading;
    for (const b of el("crewGrid").children) b.setAttribute("aria-pressed",String(b.id==="pick-"+key));
    localStorage.setItem("cedarCrew",key);
    showPortrait();
}
for (const [key,[title,show,skill,color]] of Object.entries(themes)) {
    const b=document.createElement("button");
    b.id="pick-"+key;
    b.style.setProperty("--tint",color);
    const img=new Image();
    img.alt="";
    img.hidden=true;
    img.onload=()=>img.hidden=false;
    img.onerror=()=>img.hidden=true;
    const name=document.createElement("b");
    name.textContent=title;
    const detail=document.createElement("span");
    detail.textContent=skill;
    const frame=document.createElement("div");
    frame.className="artFrame";
    frame.append(img);
    b.append(frame,name,detail);
    b.onclick=()=>{select(key);effect("preview");};
    el("crewGrid").append(b);
    art(key).then(blob=>picture(key,blob)).catch(()=>picture(key));
}
const saved=localStorage.getItem("cedarCrew");
select(Object.hasOwn(themes,saved)?saved:"zoro");
el("crewOpen").onclick=el("crewSwap").onclick=()=>panel.showModal();
el("crewClose").onclick=()=>panel.close();
el("crewFile").onclick=()=>el("portraitUpload").click();
async function save(blob) {
    const key=active;
    try {
        if (blob) {
            if (!["image/jpeg","image/png","image/webp"].includes(blob.type) || blob.size>8388608)
                throw Error("Use a JPG, PNG or WebP up to 8 MB.");
            const test=await createImageBitmap(blob);
            test.close();
        }
        await art(key,blob);
        picture(key,blob);
    } catch(err) {el("crewStatus").textContent=err.message;}
}
el("portraitUpload").onchange=e=>{
    if(e.target.files.length) save(e.target.files[0]);
    e.target.value="";
};
el("crewReset").onclick=()=>save(null);
motion.checked=localStorage.getItem("cedarMotion")!=="off";
function stop() { cancelAnimationFrame(frame); layer?.remove(); impact?.remove(); impact=null; }
function syncMotion(){
    root.classList.toggle("still",!motion.checked || reduced.matches);
    if(root.classList.contains("still")) stop();
}
motion.onchange=()=>{localStorage.setItem("cedarMotion",motion.checked?"on":"off");syncMotion();};
reduced.addEventListener("change",syncMotion);
syncMotion();
panel.onclose=stop;
window.addEventListener("pagehide",stop);
window.addEventListener("resize",stop);
function effect(mode) {
    stop();
    if(root.classList.contains("still")) return;
    const preview=mode==="preview", mini=mode==="send";
    const target=preview?el("crewGrid"):mini?document.querySelector(".composer"):el("chat");
    const box=mode==="new"?{left:0,top:0,width:innerWidth,height:innerHeight}:target.getBoundingClientRect();
    const w=box.width,h=box.height;
    if(!w || !h) return;
    const canvas=layer=document.createElement("canvas");
    canvas.className="skillFx";
    const pixel=Math.min(devicePixelRatio,1.5);
    canvas.width=w*pixel; canvas.height=h*pixel;
    const rect=preview?panel.getBoundingClientRect():{left:0,top:0};
    Object.assign(canvas.style,{position:preview?"absolute":"fixed",left:(box.left-rect.left)+"px",
        top:(box.top-rect.top+(preview?panel.scrollTop:0))+"px",width:w+"px",height:h+"px"});
    (preview?panel:document.documentElement).append(canvas);
    const ctx=canvas.getContext("2d");
    ctx.scale(pixel,pixel);
    ctx.translate(w*.5,h*.5);
    const render=window.makeCinema(ctx,w,h,active,mini);
    const duration=mini?530:1000;
    if(!mini) impact=window.cedarImpact(active,preview?target:null);
    const start=performance.now();
    function draw(now) {
        const t=Math.min(1,(now-start)/duration);
        impact?.tick(t);
        render(t);
        if(t<1) frame=requestAnimationFrame(draw); else stop();
    }
    frame=requestAnimationFrame(draw);
}
window.crewEffect=effect;
el("newChat").addEventListener("click",event=>{
    if(event.isTrusted && !document.body.classList.contains("sending")) effect("new");
});
})();
