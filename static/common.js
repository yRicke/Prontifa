const $ = (selector, root=document) => root.querySelector(selector);
const $$ = (selector, root=document) => [...root.querySelectorAll(selector)];
const esc = value => String(value ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const csrf = () => document.cookie.split("; ").find(x=>x.startsWith("csrftoken="))?.split("=")[1] || "";
async function api(url, data) {
    const res = await fetch(url, data === undefined ? {cache:"no-store"} : {method:"POST",headers:{"Content-Type":"application/json","X-CSRFToken":csrf()},body:JSON.stringify(data)});
    let payload;
    try { payload=await res.json(); } catch { throw new Error("O servidor retornou uma resposta inválida."); }
    if(!res.ok) throw new Error(payload.error || "Erro na operação.");
    return payload;
}
const statusText = {pending:"Pendente",doing:"Em andamento",done:"Concluída"};
const empty = text => '<div class="empty">'+esc(text)+'</div>';
const formData = form => Object.fromEntries(new FormData(form));
