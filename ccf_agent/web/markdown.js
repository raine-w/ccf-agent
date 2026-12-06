export function safeURL(raw) {
 try { const url=new URL(raw); return ['https:','http:','obsidian:','zotero:','file:'].includes(url.protocol)?url.href:''; } catch {return '';}
}
function inline(raw,target) {
 const pattern=/(`[^`]+`|\*\*[^*]+\*\*|\[[^\]]+\]\([^\s)]+\)|\[E\d+\])/g; let cursor=0;
 for(const match of raw.matchAll(pattern)) {
  target.append(document.createTextNode(raw.slice(cursor,match.index))); const t=match[0]; let n;
  if(t.startsWith('`')){n=document.createElement('code');n.textContent=t.slice(1,-1);}
  else if(t.startsWith('**')){n=document.createElement('strong');n.textContent=t.slice(2,-2);}
  else if(/^\[E\d+\]$/.test(t)){n=document.createElement('button');n.className='citation';n.textContent=t;n.dataset.action='citation';n.dataset.id=t.slice(1,-1);}
  else {const m=t.match(/^\[([^\]]+)\]\((.+)\)$/),url=safeURL(m[2]);n=document.createElement(url?'a':'span');n.textContent=m[1];if(url){n.href=url;n.target='_blank';n.rel='noreferrer noopener';}}
  target.append(n);cursor=match.index+t.length;
 }
 target.append(document.createTextNode(raw.slice(cursor)));
}
export function markdown(raw,target) {
 target.replaceChildren();const lines=String(raw||'').split('\n');let code=null,list=null;
 for(let i=0;i<lines.length;i++) {
  const line=lines[i];if(line.startsWith('```')){if(code)code=null;else{const pre=document.createElement('pre');code=document.createElement('code');pre.append(code);target.append(pre);}list=null;continue;}
  if(code){code.textContent+=line+'\n';continue;}if(!line.trim()){list=null;continue;}
  if(line.includes('|')&&i+1<lines.length&&/^\s*\|?\s*:?-{3}/.test(lines[i+1])){
   const wrap=document.createElement('div');wrap.className='md-table';const table=document.createElement('table');wrap.append(table);const cells=s=>s.trim().replace(/^\||\|$/g,'').split('|');
   const row=(s,tag)=>{const r=document.createElement('tr');cells(s).forEach(c=>{const n=document.createElement(tag);inline(c.trim(),n);r.append(n);});table.append(r);};row(line,'th');i+=2;for(;i<lines.length&&lines[i].includes('|');i++)row(lines[i],'td');i--;target.append(wrap);list=null;continue;
  }
  const h=line.match(/^(#{1,6})\s+(.+)/),item=line.match(/^\s*(?:[-*]|\d+\.)\s+(.+)/);let node;
  if(h){node=document.createElement('h'+Math.min(4,h[1].length));inline(h[2],node);list=null;}
  else if(item){if(!list){list=document.createElement('ul');target.append(list);}node=document.createElement('li');inline(item[1],node);list.append(node);continue;}
  else if(line.startsWith('>')){node=document.createElement('blockquote');inline(line.replace(/^>\s?/,''),node);list=null;}
  else if(/^[-*_]{3,}$/.test(line.trim())){node=document.createElement('hr');list=null;}
  else{node=document.createElement('p');inline(line,node);list=null;}target.append(node);
 }
}
