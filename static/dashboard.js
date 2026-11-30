let state={employees:[],demands:[],trainings:[],knowledge:[],recordings:[]};
let signature="";
const managerURL="/api/manager/";
const nameOf=id=>state.employees.find(e=>e.id===id)?.name || "Funcionário";
const completed=()=>state.trainings.filter(t=>t.completed);
const average=()=>completed().length ? Math.round(completed().reduce((n,t)=>n+t.score,0)/completed().length)+"%" : "—";
const notice=(message,fail=false)=>{$("#notice").textContent=message;$("#notice").className=message?(fail?"notice error":"notice success"):"";};
const statusTag=s=>'<span class="status '+esc(s)+'">'+esc(statusText[s]||s)+'</span>';
function row(title,subtitle,extra=""){return '<div class="data-row"><div><strong>'+esc(title)+'</strong><p>'+esc(subtitle)+'</p></div>'+extra+'</div>';}
function metric(label,value,caption){return '<div class="metric"><span>'+esc(label)+'</span><strong>'+esc(value)+'</strong><small>'+esc(caption)+'</small></div>';}
function render(){
    const s=state, done=s.demands.filter(d=>d.status==="done").length;
    $("#metrics").innerHTML=metric("Funcionários",s.employees.length,"Dispositivos vinculados")+metric("Demandas abertas",s.demands.length-done,"Em andamento ou pendentes")+metric("Quizzes concluídos",completed().length,"Capacitação da equipe")+metric("Média nos quizzes",average(),"Apenas os respondidos");
    $("#report-metrics").innerHTML=metric("Demandas concluídas",done+"/"+s.demands.length,"Total da equipe")+metric("Quizzes respondidos",completed().length+"/"+s.trainings.length,"Treinamentos enviados")+metric("Média de acertos",average(),"Quizzes respondidos")+metric("Registros aprovados",s.recordings.length,"Textos profissionais");
    const demandRow=d=>row(d.title,nameOf(d.employee_id)+" · "+(d.due_date||"Sem prazo"),statusTag(d.status))+'<p class="details">'+esc(d.instructions)+'</p>';
    $("#recent").innerHTML=s.demands.slice(0,5).map(demandRow).join("")||empty("Nenhuma demanda enviada.");
    $("#demand-list").innerHTML=s.demands.map(demandRow).join("")||empty("Envie uma demanda para começar.");
    $("#employee-list").innerHTML=s.employees.map(e=>row(e.name,e.role||"Sem cargo",'<span class="tag">'+esc(e.code)+'</span>')).join("")||empty("Nenhum funcionário vinculado.");
    $("#training-list").innerHTML=s.trainings.map(t=>row(t.title,nameOf(t.employee_id)+" · "+t.questions.length+" pergunta(s)",t.completed?'<span class="status done">'+t.score+'%</span>':'<span class="status pending">Pendente</span>')).join("")||empty("Nenhum quiz enviado.");
    $("#knowledge-list").innerHTML=s.knowledge.map(k=>row(k.title,"Base do assistente")+'<p class="details">'+esc(k.content)+'</p>').join("")||empty("Adicione procedimentos da empresa.");
    $("#recording-list").innerHTML=s.recordings.map(r=>row(nameOf(r.employee_id),new Date(r.created_at).toLocaleString("pt-BR"),'<button class="ghost danger" data-delete="'+r.id+'">Excluir</button>')+'<p class="details">'+esc(r.transcript)+'</p>').join("")||empty("Nenhum registro aprovado.");
    $("#report-table").innerHTML=s.employees.length?'<div class="table-wrap"><table><thead><tr><th>Funcionário</th><th>Demandas feitas</th><th>Quizzes</th><th>Média</th><th>Registros</th></tr></thead><tbody>'+s.employees.map(e=>{const d=s.demands.filter(x=>x.employee_id===e.id),t=s.trainings.filter(x=>x.employee_id===e.id),c=t.filter(x=>x.completed);return '<tr><td>'+esc(e.name)+'</td><td>'+d.filter(x=>x.status==="done").length+'/'+d.length+'</td><td>'+c.length+'/'+t.length+'</td><td>'+(c.length?Math.round(c.reduce((n,x)=>n+x.score,0)/c.length)+"%":"—")+'</td><td>'+s.recordings.filter(x=>x.employee_id===e.id).length+'</td></tr>';}).join("")+'</tbody></table></div>':empty("Vincule funcionários para gerar indicadores.");
    $$("[data-employees]").forEach(select=>{const old=select.value;select.innerHTML='<option value="">Selecione um funcionário</option>'+s.employees.map(e=>'<option value="'+e.id+'">'+esc(e.name+" · "+e.code)+'</option>').join("");if(s.employees.some(e=>String(e.id)===old))select.value=old;});
}
function apply(data){const next=JSON.stringify(data);if(next!==signature){signature=next;state=data;render();}}
async function refresh(){try{apply(await api(managerURL));}catch(e){notice(e.message,true);}}
function page(id){$$(".page").forEach(x=>x.hidden=x.id!==id);$$("[data-page]").forEach(x=>x.classList.toggle("active",x.dataset.page===id));$("#page-title").textContent=$('[data-page="'+id+'"]').textContent.trim().slice(2).trim();notice("");}
document.addEventListener("click",async e=>{
    const btn=e.target.closest("[data-page],[data-go],[data-delete]");
    if(!btn)return;
    if(btn.dataset.delete){if(!confirm("Excluir este registro revisado?"))return;try{apply(await api(managerURL,{action:"delete_recording",id:Number(btn.dataset.delete)}));notice("Registro excluído.");}catch(err){notice(err.message,true);}return;}
    page(btn.dataset.page||btn.dataset.go);
});
function bindForm(id,action,transform=x=>x,after=()=>{}){
    $(id).addEventListener("submit",async e=>{
        e.preventDefault();const form=e.currentTarget,btn=form.querySelector('button.primary');btn.disabled=true;
        try{const data=transform(formData(form));apply(await api(managerURL,{...data,action}));form.reset();after();notice("Operação realizada com sucesso.");}catch(err){notice(err.message,true);}finally{btn.disabled=false;}
    });
}
bindForm("#pair","pair");bindForm("#demand","demand");bindForm("#knowledge-form","knowledge");
let questionCount=0;
function addQuestion(){
    if($$(".question").length>=20)return;
    const q=document.createElement("fieldset");q.className="question";q.innerHTML='<legend>Pergunta '+(++questionCount)+'</legend><label>Enunciado<input required maxlength="240" class="prompt"></label><label>Alternativa A<input required maxlength="150" class="option"></label><label>Alternativa B<input required maxlength="150" class="option"></label><label>Alternativa C (opcional)<input maxlength="150" class="option"></label><label>Alternativa D (opcional)<input maxlength="150" class="option"></label><label>Resposta correta<select class="correct"><option value="0">A</option><option value="1">B</option><option value="2">C</option><option value="3">D</option></select></label><button type="button" class="ghost danger remove-question">Remover</button>';
    q.querySelector(".remove-question").onclick=()=>{if($$(".question").length>1)q.remove();};$("#questions").append(q);
}
$("#add-question").onclick=addQuestion;addQuestion();
bindForm("#training","training",data=>({...data,questions:$$(".question").map(q=>{const raw=$$(".option",q).map(x=>x.value.trim()),correct=Number($(".correct",q).value);if(!raw[correct]||(!raw[2]&&raw[3]))throw new Error("Preencha as alternativas em ordem e marque uma resposta preenchida.");return {prompt:$(".prompt",q).value,options:raw.filter(Boolean),correct};})}),()=>{$("#questions").innerHTML="";questionCount=0;addQuestion();});
$("#export").onclick=()=>{
    const rows=[["Funcionário","Demandas concluídas","Total de demandas","Quizzes concluídos","Total de quizzes","Média (%)","Registros"]];
    state.employees.forEach(e=>{const d=state.demands.filter(x=>x.employee_id===e.id),t=state.trainings.filter(x=>x.employee_id===e.id),c=t.filter(x=>x.completed);rows.push([e.name,d.filter(x=>x.status==="done").length,d.length,c.length,t.length,c.length?Math.round(c.reduce((n,x)=>n+x.score,0)/c.length):"",state.recordings.filter(x=>x.employee_id===e.id).length]);});
    const cell=v=>{let s=String(v);if(/^[=+@\-\t\r]/.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"';};
    const url=URL.createObjectURL(new Blob(["\ufeff"+rows.map(r=>r.map(cell).join(";")).join("\r\n")],{type:"text/csv;charset=utf-8"}));const a=document.createElement("a");a.href=url;a.download="prontifa-relatorio.csv";a.click();URL.revokeObjectURL(url);
};
refresh();setInterval(refresh,3000);
