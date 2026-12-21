// Procedural emissive trails, projected orbits and ballistic sparks.
// Portraits stay in the document and are never sampled or transformed here.
window.makeCinema = function(c,w,h,theme,mini){
    const {sin,cos,PI,pow,exp}=Math, tau=PI*2;
    const clamp=v=>Math.max(0,Math.min(1,v));
    const out=v=>1-pow(1-clamp(v),3);
    const R=Math.min(w*.18,h*.29), W=w/2, H=h/2;
    const palette={zoro:"#46ffb2",luffy:"#ff5122",naruto:"#1ebaff",goku:"#338aff",gojo:"#9c42ff"};
    const base=palette[theme];
    let seed=9147;
    const rnd=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
    const dust=Array.from({length:mini?46:150},()=>[rnd()*tau,.2+rnd()*1.6,rnd(),rnd(),rnd()]);
    const glowCache=new Map();
    function glow(x,y,rx,ry,color,a=1){
        if(rx<=0 || ry<=0 || a<=0)return;
        if(!glowCache.has(color)){
            const s=document.createElement("canvas");s.width=s.height=192;
            const d=s.getContext("2d"),g=d.createRadialGradient(96,96,0,96,96,96);
            for(const [p,alpha] of [[0,"ff"],[.12,"c0"],[.35,"58"],[.62,"19"],[1,"00"]])
                g.addColorStop(p,color+alpha);
            d.fillStyle=g;d.fillRect(0,0,192,192);glowCache.set(color,s);
        }
        c.save();c.globalAlpha*=clamp(a);c.drawImage(glowCache.get(color),x-rx,y-ry,2*rx,2*ry);c.restore();
    }
    function stroke(color,size,alpha,fn){
        if(alpha<=0 || size<=0)return;
        c.save();c.globalAlpha*=clamp(alpha);c.lineWidth=size;c.strokeStyle=color;
        c.beginPath();fn();c.stroke();c.restore();
    }
    function ring(x,y,r,ry,angle,color,a,size=1){
        if(r>0 && ry>0)stroke(color,size,a,()=>c.ellipse(x,y,r,ry,angle,0,tau));
    }
    function flare(x,y,k,color){
        glow(x,y,R*k*2,R*k*2,color,.9);
        glow(x,y,w*.49*k,5*k,color);
        glow(x,y,R*.44*k,R*.44*k,"#ffffff");
    }
    function burst(x,y,p,color,stretch=1){
        if(p<=0 || p>=1)return;
        for(const [a,v,z,delay,q] of dust){
            const u=clamp((p-delay*.12)*1.2),depth=1+z*1.7;
            const dist=R*v*(1-exp(-u*3))*depth;
            const dx=cos(a)*dist*stretch,dy=sin(a)*dist;
            const X=x+dx,Y=y+dy+R*u*u*.63;
            const tail=(1-u)*(.02+.12*q);
            stroke(q<.18?"#fff8da":color,.45+z*z*2,(1-u)*v,()=>{
                c.moveTo(X,Y);c.lineTo(X-dx*tail,Y-(dy+R*u*u)*tail);
            });
            if(z>.74)glow(X,Y,6*z,6*z,color,1-u);
        }
    }
    function slash(t,angle,dir){
        if(t<0 || t>1)return;
        c.save();c.rotate(angle);c.scale(dir,1);
        const k=clamp(t*3.6),end=w*(k*1.24-.62);
        const start=-w*.62+out((t-.29)/.71)*w*1.24;
        const y=x=>R*(.15-1.5*x*x/(w*w));
        const mid=(start+end)/2;
        c.globalAlpha*=1-t*t;
        for(const [size,color,opacity] of [[.37,base,.09],[.18,base,.22],[.07,base,.7],[.024,"#ffffff",1]]){
            const width=R*size*(1-t);
            c.fillStyle=color;c.save();c.globalAlpha*=opacity;c.beginPath();c.moveTo(start,y(start));
            c.quadraticCurveTo(mid,y(mid)*2-(y(start)+y(end))/2-width,end,y(end));
            c.quadraticCurveTo(mid,y(mid)*2-(y(start)+y(end))/2+width,start,y(start));
            c.fill();c.restore();
        }
        for(let i=0;i<14;i++){
            const x=mid+sin(13*i)*(end-start)*.42;
            const off=sin(i*3.8)*R*(.064+t*.18);
            stroke(base,.7,.55,()=>{c.moveTo(x,y(x)+off);c.lineTo(x-w*.12,y(x-w*.12)+off*.8);});
        }
        flare(end,y(end),.48,base);c.restore();
    }
    function plasma(x,y,r,t,color,squash=1){
        if (r<1)return;
        c.save();c.translate(x,y);c.scale(squash,1);
        for(let i=0;i<(mini?9:26);i++){
            const a=i*2.4+t*1.9, span=.65+sin(i*39)*.42;
            const path=new Path2D();
            for(let j=0;j<=56;j++){
                const theta=a+span*j/56;
                const phase=theta*8+t*6;
                const n=sin(phase+i*.2)*.11+cos(phase*3.8-i)*.034+sin(phase*13+i)*.012;
                const d=r*(1+n+.16*sin(i*19+t*4));
                path.lineTo(d*cos(theta),d*sin(theta));
            }
            for(const [width,opacity] of [[11,.08],[4,.19],[1,.9]]){
                c.save();c.globalAlpha*=opacity;c.strokeStyle=color;c.lineWidth=width;c.stroke(path);c.restore();
            }
        }
        c.restore();
    }
    function sphere(x,y,r,t,color){
        if(r<1)return;
        glow(x,y,2*r,2*r,color,.75);
        c.save();c.translate(x,y);
        for(let i=0;i<23;i++){
            const a=i*2.399+t*4,tilt=sin(i*11.1+t*2.7),p=i*.81+t*(4+i%7);
            const radius=r*(.72+.29*sin(i*5+t));
            const z=cos(p)*tilt;
            stroke(i%4?color:"#dffcff",(.45+1.4*(z+1))*(mini?.6:1),.46+.35*z,()=>{
                c.ellipse(0,0,radius,radius*(.05+.94*Math.abs(tilt)),a,p,p+PI*1.2);
            });
        }
        plasma(0,0,r*.9,t,color);
        glow(-r*.16,-r*.14,r*.88,r*.88,"#c6fcff",.74);
        c.restore();
    }
    return t=>{
        c.clearRect(-W,-H,w,h);c.save();
        c.globalAlpha=clamp(t*11)*clamp((1-t)*4);
        c.fillStyle=mini?"#01061145":"#010510ab";c.fillRect(-W,-H,w,h);
        if(theme==="zoro" && !mini && t>.26){
            const u=(t-.26)/.74;
            const gap=Math.min(1,u*10)*Math.pow(1-u,1.45)*Math.min(64,w*.07);
            const cut=()=>{c.moveTo(-W*1.1,h*.275);c.lineTo(W*1.1,-h*.275);};
            stroke(base,gap+3,.78,cut);
            stroke("#010509",gap,1,cut);
        }
        c.globalCompositeOperation="lighter";
        for(const [a,v,z,q] of dust){
            const d=R*(.4+2.3*v)*(1-t*.65);
            glow(cos(a)*d*1.45,sin(a)*d,z*3+.3,z*3+.3,base,.25+.25*sin(q*31+t*10));
        }
        if(theme==="zoro"){
            slash(t*1.5,-.36,1);slash((t-.14)*1.48,.38,-1);slash((t-.32)*1.53,-.09,1);
            flare(0,R*.14,exp(-Math.abs(t-.46)*15),base);
            burst(0,R*.14,(t-.28)*1.35,"#a1ffd9",1.5);
        } else if(theme==="luffy"){
            const p=clamp((t-.17)*4.4),x=W*(-.87+.99*p*p-.94*out((t-.48)*2.6));
            for(let i=0;i<50;i++){
                const y=R*sin(i*14)*(.3+i%6*.25);
                stroke(i%5?base:"#ffd36e",.45+i%4,.5*p,()=>{
                    c.moveTo(-W,y);c.quadraticCurveTo(x*.4,y*.55,x,y*.1);
                });
            }
            flare(x,0,.8,base);
            const u=clamp((t-.39)*1.7);
            plasma(W*.12,0,R*out(u)*1.8,t,"#ff9922",.78);
            flare(W*.12,0,1.6*exp(-u*5),"#ff6315");
            burst(W*.12,0,u,"#ffb345",1.3);
        } else if(theme==="naruto"){
            const r=R*(.1+out(t*1.9)*.88);
            for(let i=0;i<12;i++){
                stroke("#76dfff",1.3,.52,()=>{
                    for(let j=0;j<=54;j++){
                        const u=j/54,a=t*8+i*tau/12+u*3,d=r*(.85+3*u*u);
                        c.lineTo(d*cos(a),d*sin(a)*.76);
                    }
                });
            }
            sphere(0,0,r,t,base);burst(0,0,(t-.54)*1.9,"#8eeaff");
        } else if(theme==="goku"){
            const x=-W*.64,p=clamp((t-.39)*4.7),k=clamp(t*3);
            sphere(x,0,R*k*.65,t,base);
            if(p){
                const end=x+w*p;
                const rad=R*(.95+.06*sin(t*48));
                const beam=c.createLinearGradient(0,-rad,0,rad);
                for(const [at,col] of [[0,"#225bff00"],[.26,"#125aff60"],[.38,"#15d4ffcb"],[.46,"#fcffff"],[.54,"#fcffff"],[.62,"#15d4ffcb"],[.74,"#125aff60"],[1,"#225bff00"]])
                    beam.addColorStop(at,col);
                c.fillStyle=beam;c.fillRect(x,-rad,end-x,rad*2);
                flare(x,0,1.35,"#16d4ff");
                for(let j=0;j<8;j++){
                    const phase=(j/8+t*3)%1;
                    glow(x+(end-x)*phase,sin(j*8+t*30)*R*.2,R*.8,R*.24,"#53dfff",.58);
                }
                for(let i=0;i<14;i++){
                    const y=sin(i*24+t*6)*R*.66;
                    stroke("#8efaff",1.4,.75,()=>{c.moveTo(x,0);c.bezierCurveTo(x+w*.24,y*2,end-w*.2,-y,end,y);});
                }
                flare(end,0,1,base);
            }
            burst(x,0,(t-.36)*1.65,"#a4f9ff");
        } else {
            const p=clamp(t/.59),d=W*.52*(1-p*p);
            for(let i of [-1,1]){
                const x=d*i,y=i*sin(t*11)*d*.33,color=i>0?"#126fff":"#ff144d";
                glow(x,y,R*1.55,R*1.55,color);
                sphere(x,y,R*.39*(1-p*p),t*i,color);
            }
            const u=clamp((t-.46)*1.9);
            if(u){
                flare(0,0,1.45*sin(u*PI),base);
                plasma(0,0,R*u*2.1,t,"#cb6bff");
                for(let i=0;i<11;i++){
                    const a=i*2.4+t*.2;
                    const arc=new Path2D();
                    for(let j=0;j<40;j++){
                        const d=R*u*(.65+j*.088),off=sin(j*.52+t*20+i)*.11+cos(i+j*33+t*13)*.05;
                        arc.lineTo(cos(a+off)*d,sin(a+off)*d);
                    }
                    c.save();c.strokeStyle=base;c.shadowBlur=8;c.shadowColor=base;c.globalAlpha*=.7*(1-u);c.stroke(arc);c.restore();
                }
                burst(0,0,u,"#e28cff");
            }
        }
        c.restore();
    };
};

// Displace the actual interface pixels, leaving the DOM and hit targets intact.
window.cedarImpact = function(theme, target) {
    const ns="http://www.w3.org/2000/svg";
    const svg=document.createElementNS(ns,"svg");
    svg.setAttribute("aria-hidden","true");
    svg.style.cssText="position:fixed;width:0;height:0;pointer-events:none";
    const map=document.createElement("canvas");
    map.width=480;map.height=320;
    const ctx=map.getContext("2d"), pixels=ctx.createImageData(map.width,map.height);
    for(let j=0;j<map.height;j++) for(let i=0;i<map.width;i++){
        const x=i/map.width-.5,y=j/map.height-.5;
        const r=Math.hypot(x,y), angle=Math.atan2(y,x);
        const fall=Math.max(0,1-r*1.6);
        let dx=0,dy=0;
        switch(theme){
            case "zoro": {
                const side=Math.sign(y+x*.5);
                dx=.31*side;
                dy=-.39*side;
                break;
            }
            case "luffy":
                dx=-.49*Math.exp(-12*y*y)*Math.cos(4*x);
                dy=.45*y*fall;
                break;
            case "naruto":
                dx=-Math.sin(angle)*fall*.48;
                dy=Math.cos(angle)*fall*.48;
                break;
            case "goku":
                dx=-Math.exp(-56*y*y)*.34;
                dy=-Math.sign(y)*Math.exp(-24*y*y)*.42;
                break;
            case "gojo":
                dx=Math.cos(angle)*fall*.46;
                dy=Math.sin(angle)*fall*.46;
                break;
        }
        const n=(j*map.width+i)*4;
        pixels.data[n]=127.5+255*dx;
        pixels.data[n+1]=127.5+255*dy;
        pixels.data[n+3]=255;
    }
    ctx.putImageData(pixels,0,0);
    const id="cedar-impact";
    svg.innerHTML='<defs><filter id="'+id+'" x="0" y="0" width="100%" height="100%" color-interpolation-filters="sRGB"><feImage width="100%" height="100%" preserveAspectRatio="none" result="field"/><feDisplacementMap in="SourceGraphic" in2="field" xChannelSelector="R" yChannelSelector="G" scale="0"/></filter></defs>';
    svg.querySelector("feImage").setAttribute("href",map.toDataURL());
    const displacement=svg.querySelector("feDisplacementMap");
    document.body.append(svg);
    const nodes=[target || document.body];
    for(const node of nodes)node.style.filter="url(#"+id+")";
    const impact={zoro:.26,luffy:.37,naruto:.23,goku:.37,gojo:.49}[theme];
    const amount=target?32:Math.min(105,innerWidth*.11);
    return {
        tick(t){
            const u=Math.max(0,(t-impact)/(1-impact));
            const force=Math.min(1,u*10)*Math.pow(1-u,1.45);
            const strength=theme==="luffy"?Math.cos(u*10):theme==="goku"?Math.sin(u*16):1;
            displacement.setAttribute("scale",amount*force*strength);
        },
        remove(){
            for(const node of nodes) node.style.removeProperty("filter");
            svg.remove();
        }
    };
};
