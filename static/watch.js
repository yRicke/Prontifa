let code=(new URLSearchParams(location.search).get("code")||"AXB123").toUpperCase();
if(!/^[A-Z0-9]{6}$/.test(code))code="AXB123";
let state={employee:null,demands:[],trainings:[]},active="home",signature="",recognition=null,listening=false,quiz=null,quizAnswers=[],questionIndex=0;
const url=()=>"/api/watch/"+encodeURIComponent(code)+"/";
const screen=$("#watch-body");
$("#outer-code").textContent=code;
const notice=(message,error=false)=>{$("#watch-notice").textContent=message;$("#watch-notice").className=message?(error?"watch-error":"watch-success"):"";};
function tick(){$("#clock").textContent=new Date().toLocaleTimeString("pt-BR",{hour:"2-digit",minute:"2-digit"});}
tick();setInterval(tick,10000);
$("#change-code").onsubmit=e=>{e.preventDefault();location.href="/watch/?code="+encodeURIComponent(formData(e.currentTarget).code.toUpperCase());};
function header(title){return '<div class="app-header"><button class="back" data-view="home" aria-label="Voltar">‹</button><strong>'+esc(title)+'</strong></div>';}
function home(){
    if(!state.employee){screen.innerHTML='<div class="pair-screen"><span class="watch-logo">P</span><small>PRONTIFA OS</small><h2>Vamos conectar.</h2><p>Informe este código ao gestor:</p><strong class="pair-code">'+esc(code)+'</strong><p><span class="pulse"></span> Aguardando vínculo</p></div>';return;}
    const open=state.demands.filter(d=>d.status!=="done").length,pending=state.trainings.filter(t=>!t.completed).length;
    screen.innerHTML='<div class="watch-greeting"><small>SEU WORKSPACE</small><h2>Olá, '+esc(state.employee.name.split(" ")[0])+'!</h2><span>'+esc(state.employee.role||"Funcionário")+'</span></div><div class="app-grid"><button data-view="record" class="app-tile"><span class="app-icon record-icon">●</span>Gravador</button><button data-view="demands" class="app-tile"><span class="app-icon demand-icon">☷'+(open?'<i>'+open+'</i>':'')+'</span>Demandas</button><button data-view="chat" class="app-tile"><span class="app-icon chat-icon">✦</span>Chat</button><button data-view="trainings" class="app-tile"><span class="app-icon training-icon">▤'+(pending?'<i>'+pending+'</i>':'')+'</span>Treinamentos</button></div>';
}
function demands(){screen.innerHTML=header("Demandas")+(state.demands.map(d=>'<article class="watch-card"><small>'+esc(statusText[d.status])+'</small><strong>'+esc(d.title)+'</strong><p>'+esc(d.instructions)+'</p>'+(d.due_date?'<small>Prazo: '+esc(d.due_date)+'</small>':'')+(d.status!=="done"?'<button class="watch-button" data-status="'+(d.status==="pending"?"doing":"done")+'" data-id="'+d.id+'">'+(d.status==="pending"?"Iniciar":"Concluir")+'</button>':'<span class="done-text">✓ Concluída</span>')+'</article>').join("")||empty("Nenhuma demanda."));}
function trainings(){screen.innerHTML=header("Treinamentos")+(state.trainings.map(t=>'<article class="watch-card"><small>'+t.questions.length+' pergunta(s)</small><strong>'+esc(t.title)+'</strong>'+(t.completed?'<span class="done-text">✓ Nota: '+t.score+'%</span>':'<button class="watch-button" data-quiz="'+t.id+'">Iniciar quiz</button>')+'</article>').join("")||empty("Nenhum treinamento."));}
function renderQuiz(){
    const q=quiz.questions[questionIndex];screen.innerHTML=header("Quiz")+'<div class="quiz-progress"><span style="width:'+((questionIndex+1)/quiz.questions.length*100)+'%"></span></div><small class="quiz-count">PERGUNTA '+(questionIndex+1)+' / '+quiz.questions.length+'</small><h3 class="quiz-prompt">'+esc(q.prompt)+'</h3><div class="answers">'+q.options.map((o,i)=>'<button data-answer="'+i+'"><span>'+String.fromCharCode(65+i)+'</span>'+esc(o)+'</button>').join("")+'</div>';
}
function chat(){screen.innerHTML=header("Assistente")+'<div id="messages" class="messages"><p class="bubble bot">Olá! Posso ajudar com demandas, treinamentos e procedimentos da empresa.</p></div><form id="chat-form"><input name="question" required maxlength="1000" placeholder="Sua dúvida..."><button aria-label="Enviar" class="watch-button">↑</button></form>';
    $("#chat-form").onsubmit=async e=>{e.preventDefault();const f=e.currentTarget,question=formData(f).question,btn=f.querySelector("button");const messages=$("#messages");const append=(s,c)=>{const p=document.createElement("p");p.className="bubble "+c;p.textContent=s;messages.append(p);screen.scrollTop=screen.scrollHeight;};append(question,"user");f.reset();btn.disabled=true;try{const r=await api(url()+"chat/",{question});if(active==="chat")append(r.reply+(r.mode==="demo"?" [Modo demo]":""),"bot");}catch(err){if(active==="chat")append(err.message,"bot");}finally{btn.disabled=false;}};
}
function stopSpeech(){if(recognition){recognition.onresult=null;recognition.onend=null;recognition.onerror=null;try{recognition.stop();}catch{}recognition=null;}listening=false;}
function record(){
    screen.innerHTML=header("Gravador")+'<div class="record-view"><div class="record-circle">●</div><p>Capture apenas um trecho profissional autorizado.</p><label class="consent"><input type="checkbox" id="permission"> Tenho autorização de todos os envolvidos.</label><button id="record-toggle" class="watch-button" disabled>Iniciar transcrição</button><small id="speech-state">Microfone desligado</small><label>Revise e remova dados pessoais antes de enviar.<textarea id="transcript" maxlength="6000" placeholder="Transcrição ou nota profissional..."></textarea></label><label class="consent"><input type="checkbox" id="approved"> Revisei e autorizo este texto.</label><button id="send-record" class="watch-button" disabled>Enviar registro</button><small>O áudio bruto não é armazenado pelo Prontifa. Use apenas dados fictícios.</small></div>';
    const Speech=window.SpeechRecognition||window.webkitSpeechRecognition;
    const toggle=$("#record-toggle"),status=$("#speech-state");
    if(!Speech){status.textContent="Voz indisponível neste navegador. Digite a nota.";}
    function controls(){toggle.disabled=!Speech||!$("#permission").checked;$("#send-record").disabled=listening||!$("#permission").checked||!$("#approved").checked||!$("#transcript").value.trim();}
    $("#permission").onchange=()=>{if(!$("#permission").checked&&listening){stopSpeech();toggle.textContent="Iniciar transcrição";status.textContent="Microfone desligado";}controls();};$("#approved").onchange=controls;$("#transcript").oninput=()=>{$("#approved").checked=false;controls();};
    toggle.onclick=()=>{if(listening){stopSpeech();toggle.textContent="Iniciar transcrição";status.textContent="Microfone desligado";controls();return;}
        if(!Speech||!$("#permission").checked)return;
        recognition=new Speech();recognition.lang="pt-BR";recognition.continuous=true;recognition.interimResults=false;
        recognition.onresult=e=>{if(active!=="record")return;let text=$("#transcript").value;for(let i=e.resultIndex;i<e.results.length;i++)if(e.results[i].isFinal)text+=" "+e.results[i][0].transcript;$("#transcript").value=text.trim().slice(0,6000);$("#approved").checked=false;controls();};
        recognition.onend=()=>{listening=false;recognition=null;toggle.textContent="Iniciar transcrição";status.textContent="Microfone desligado";controls();};
        recognition.onerror=e=>{status.textContent="Erro de voz: "+e.error;};
        try{recognition.start();listening=true;toggle.textContent="Parar transcrição";status.textContent="● Capturando voz";$("#approved").checked=false;controls();}catch(err){notice(err.message,true);}
    };
    $("#send-record").onclick=async()=>{const btn=$("#send-record");btn.disabled=true;try{await api(url(),{action:"record",transcript:$("#transcript").value,approved:$("#approved").checked&&$("#permission").checked&&!listening});record();notice("Registro enviado.");}catch(err){notice(err.message,true);controls();}};
}
function show(view){if(active==="record")stopSpeech();active=state.employee?view:"home";notice("");screen.scrollTop=0;({home,demands,trainings,chat,record,quiz:renderQuiz}[active]||home)();}
function apply(next){const json=JSON.stringify(next);if(json===signature)return;const wasPaired=!!state.employee;state=next;signature=json;$("#connection").innerHTML='<i class="online-dot"></i> '+(state.employee?"Vinculado":"Aguardando vínculo");if(!state.employee||!wasPaired){show("home");return;}if(["home","demands","trainings"].includes(active))({home,demands,trainings}[active])();}
async function refresh(){try{apply(await api(url()));}catch(e){$("#connection").textContent="Servidor indisponível";if(!signature)notice(e.message,true);}}
$("#watch-home").onclick=()=>show("home");
screen.addEventListener("click",async e=>{
    const btn=e.target.closest("button");if(!btn)return;
    if(btn.dataset.view){show(btn.dataset.view);return;}
    if(btn.dataset.status){btn.disabled=true;try{apply(await api(url(),{action:"status",id:Number(btn.dataset.id),status:btn.dataset.status}));notice("Demanda atualizada.");}catch(err){notice(err.message,true);btn.disabled=false;}return;}
    if(btn.dataset.quiz){quiz=state.trainings.find(t=>t.id===Number(btn.dataset.quiz));quizAnswers=[];questionIndex=0;show("quiz");return;}
    if(btn.dataset.answer!==undefined&&active==="quiz"){quizAnswers[questionIndex]=Number(btn.dataset.answer);if(questionIndex+1<quiz.questions.length){questionIndex++;renderQuiz();return;}$$("[data-answer]").forEach(b=>b.disabled=true);try{apply(await api(url(),{action:"quiz",id:quiz.id,answers:quizAnswers}));const result=state.trainings.find(t=>t.id===quiz.id);active="result";screen.innerHTML=header("Resultado")+'<div class="result"><span>✓</span><strong>'+result.score+'%</strong><p>Treinamento concluído!</p><button class="watch-button" data-view="trainings">Voltar</button></div>';}catch(err){notice(err.message,true);$$("[data-answer]").forEach(b=>b.disabled=false);}}
});
window.addEventListener("pagehide",stopSpeech);
document.addEventListener("visibilitychange",()=>{if(document.hidden&&listening){stopSpeech();if(active==="record")record();}});
home();refresh();setInterval(refresh,2000);
