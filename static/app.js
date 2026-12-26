"use strict";
const $=id=>document.getElementById(id);
const escapeHtml=value=>String(value??"").replace(/[&<>"']/g,ch=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
let state=null, lastSeq=0, balls=[], rankings=[], messages=[], ownPredictions=[];
let predictionError="", predictionErrorKey="";
let token=sessionStorage.getItem("krikbuzz-token")||"", user=null, socket=null, retry=null, paused=false, reconnecting=false, replayFrom=0, signupMode=false;
try{user=JSON.parse(sessionStorage.getItem("krikbuzz-user")||"null")}catch{user=null}
const authDialog=$("authDialog");
const matchUrl="/api/matches/demo";
function status(el,message,error=false){el.textContent=message;el.classList.toggle("error",error)}
async function api(path,options={}){
 const headers={"Content-Type":"application/json",...(options.headers||{})};
 const requestToken=token;
 if(requestToken)headers.Authorization="Bearer "+requestToken;
 const response=await fetch(path,{...options,headers});
 let data;try{data=await response.json()}catch{throw new Error("Server response unavailable. Try again.")}
 if(!response.ok){
  if(response.status===401 && requestToken && requestToken===token && !path.startsWith("/api/auth/"))clearSession();
  throw new Error(typeof data.detail==="string"?data.detail:"Please check the supplied data.");
 }
 return data;
}
function ballClass(v){return v==="4"?"four":v==="6"?"six":v==="W"?"wicket":["Wd","Nb"].includes(v)?"extra":""}
function ballMarkup(b){return '<span class="ball '+ballClass(b.outcome)+'" title="'+escapeHtml(b.outcome)+'">'+escapeHtml(b.outcome)+'</span>'}
function setConnection(text,online){$("connection").innerHTML="<i></i> "+escapeHtml(text);$("connection").classList.toggle("connected",online)}
function showView(name){
 document.querySelectorAll(".view").forEach(e=>e.hidden=e.id!==name);
 document.querySelectorAll(".tabs [data-view]").forEach(e=>{e.setAttribute("aria-selected",String(e.dataset.view===name));e.tabIndex=e.dataset.view===name?0:-1});
 if(name==="predictions")loadPredictions();
}
document.querySelectorAll("[data-view]").forEach(b=>b.addEventListener("click",()=>showView(b.dataset.view)));
document.querySelector(".tabs").addEventListener("keydown",e=>{
 if(!["ArrowLeft","ArrowRight","Home","End"].includes(e.key))return;
 const tabs=[...document.querySelectorAll(".tabs button")], i=tabs.indexOf(document.activeElement);
 if(i<0)return;e.preventDefault();let next=e.key==="Home"?0:e.key==="End"?tabs.length-1:(i+(e.key==="ArrowRight"?1:-1)+tabs.length)%tabs.length;tabs[next].focus();showView(tabs[next].dataset.view);
});
function teamLogo(el,team){el.textContent=team==="Chennai Chargers"?"CC":"MM";el.classList.toggle("amber",team==="Chennai Chargers");el.classList.toggle("blue",team!=="Chennai Chargers")}
function renderScore(){
 if(!state)return;
 $("inningsLabel").textContent="Match "+state.cycle+" · Innings "+((state.innings-1)%2+1);
 $("sequence").textContent="Sequence #"+state.seq;
 $("batTeam").textContent=state.battingTeam;$("bowlTeam").textContent=state.bowlingTeam;
 teamLogo($("batLogo"),state.battingTeam);teamLogo($("bowlLogo"),state.bowlingTeam);
 $("score").textContent=state.runs+"/"+state.wickets;$("overs").textContent=state.overs+" overs";
 $("otherScore").textContent=state.firstInnings?state.firstInnings.runs+"/"+state.firstInnings.wickets:"—";
 $("bowlStatus").textContent=state.firstInnings?state.firstInnings.overs+" OVERS":"BOWLING";
 $("matchMessage").textContent=state.ended?state.result:state.target?state.battingTeam+" need "+state.runsNeeded+" runs from "+state.ballsLeft+" legal balls · Target "+state.target:state.battingTeam+" batting first · "+state.ballsLeft+" legal balls remaining";
 $("rr").textContent=state.runRate.toFixed(2);$("rrr").textContent=state.requiredRate==null?"—":state.requiredRate.toFixed(2);$("left").textContent=state.ballsLeft;$("extras").textContent=state.extras;
 renderPredictions();renderScorecard();
}
function renderBalls(){
 const recent=balls.filter(b=>state&&b.innings===state.innings).slice(-10);
 $("recent").innerHTML=recent.length?recent.map(ballMarkup).join(""):"No deliveries yet.";
 $("feed").innerHTML=balls.length?balls.slice(-16).reverse().map(b=>'<div class="feed-row"><div class="feed-over">'+escapeHtml(b.score.overs)+'</div>'+ballMarkup(b)+'<div><div class="feed-title">'+escapeHtml(b.commentary)+'</div><div class="feed-caption">'+escapeHtml(b.batter)+' · Seq '+escapeHtml(b.seq)+' · '+(b.commentarySource==="llm"?"AI commentary":b.commentarySource==="llm-cache"?"Cached AI commentary":"Ball data")+'</div></div></div>').join(""):'<p class="empty">Waiting for the first delivery…</p>';
}
function table(headers,rows){return '<div class="table-wrap"><table><thead><tr>'+headers.map(x=>"<th scope=col>"+escapeHtml(x)+"</th>").join("")+'</tr></thead><tbody>'+rows.map(row=>"<tr>"+row.map(x=>"<td>"+escapeHtml(x)+"</td>").join("")+"</tr>").join("")+"</tbody></table></div>"}
function battingTable(players){return table(["Batter","R","B","SR","Status"],players.map(p=>[p.name,p.runs,p.balls,p.balls?(100*p.runs/p.balls).toFixed(1):"—",p.out?"Out":p.balls?"Batting / not out":"Yet to bat"]))}
function renderScorecard(){
 if(!state)return;
 $("cardTitle").textContent=state.battingTeam+" · "+state.runs+"/"+state.wickets;
 $("scoreTable").innerHTML=battingTable(state.batters);
 $("firstTable").innerHTML=state.firstInnings?'<h2 class="table-title">'+escapeHtml(state.firstInnings.team)+" · "+escapeHtml(state.firstInnings.runs+"/"+state.firstInnings.wickets)+"</h2>"+battingTable(state.firstInnings.batters):"";
}
function renderRanks(){
 const empty='<p class="empty">No fans have predicted yet. Be the first!</p>';
 $("ranks").innerHTML=rankings.length?table(["Rank","Fan","Points","Scored overs"],rankings.map((p,i)=>[i+1,p.name,p.points,p.scoredPredictions])):empty;
 $("miniRanks").innerHTML=rankings.length?table(["Fan","Points"],rankings.slice(0,3).map(p=>[p.name,p.points])):empty;
}
function renderPredictions(){
 if(!state)return;
 const label="Innings "+state.predictionInnings+" · Over "+state.nextOver;
 $("nextOver").textContent="Over "+state.nextOver;$("predOver").textContent=label;
 const existing=ownPredictions.find(p=>p.innings===state.predictionInnings&&p.over===state.nextOver);
 document.querySelectorAll("[data-bucket]").forEach(b=>{b.disabled=Boolean(existing)||user?.role==="admin"||paused;b.classList.toggle("selected",existing?.bucket===b.dataset.bucket)});
 const message=existing?"Prediction recorded: "+existing.bucket+" runs.":!user?"Sign in to make a prediction.":user.role==="admin"?"Only fans can predict.":"Open for "+label+".";
 const key=state.predictionInnings+":"+state.nextOver;
 if(predictionErrorKey!==key)predictionError="";
 document.querySelectorAll(".predictionStatus").forEach(e=>status(e,predictionError||message,!!predictionError));
 $("history").innerHTML=!user?"Sign in to view your predictions.":ownPredictions.length?table(["Innings","Over","Bucket","Actual runs","Points"],ownPredictions.map(p=>[p.innings,p.over,p.bucket,p.actual_runs===-1?"Void":p.actual_runs??"Pending",p.points??"—"])):"No predictions yet.";
}
async function loadPredictions(){
 if(!user){ownPredictions=[];renderPredictions();return;}
 try{ownPredictions=(await api(matchUrl+"/predictions")).predictions;renderPredictions()}catch(e){status($("history"),e.message,true)}
}
document.querySelectorAll("[data-bucket]").forEach(b=>b.addEventListener("click",async()=>{
 if(!user){authDialog.showModal();return}if(!state)return;
 const payload={innings:state.predictionInnings,over:state.nextOver,bucket:b.dataset.bucket};
 b.disabled=true;
 try{await api(matchUrl+"/predictions",{method:"POST",body:JSON.stringify(payload)});predictionError="";await loadPredictions();await refreshRanks()}
 catch(e){predictionError=e.message;predictionErrorKey=payload.innings+":"+payload.over;renderPredictions();}
}));
async function refreshRanks(){try{rankings=(await api(matchUrl+"/leaderboard")).leaderboard;renderRanks()}catch(e){$("ranks").textContent=e.message}}
function renderChat(){
 const el=$("messages");
 el.innerHTML=messages.length?messages.map(m=>'<div class="message"><b>'+escapeHtml(m.name)+'</b><time>'+escapeHtml(new Date(m.createdAt*1000).toLocaleTimeString([], {hour:"2-digit",minute:"2-digit"}))+'</time><div>'+escapeHtml(m.text)+'</div></div>').join(""):'<p class="empty">No messages yet. Start the conversation.</p>';
 el.scrollTop=el.scrollHeight;
}
function pushChat(m){if(!messages.some(x=>x.id===m.id)){messages.push(m);messages=messages.slice(-50);renderChat()}}
async function refreshChat(){try{const latest=(await api(matchUrl+"/chat")).messages;messages=[...new Map([...messages,...latest].map(m=>[m.id,m])).values()].sort((a,b)=>a.id-b.id).slice(-50);renderChat()}catch(e){$("messages").textContent=e.message}}
$("chatForm").addEventListener("submit",async e=>{
 e.preventDefault();if(!user){authDialog.showModal();return;}
 const text=$("message").value.trim();if(!text)return;
 const button=e.target.querySelector("button");button.disabled=true;status($("chatError"),"Checking message…");
 try{pushChat(await api(matchUrl+"/chat",{method:"POST",body:JSON.stringify({text})}));$("message").value="";status($("chatError"),"")}
 catch(err){status($("chatError"),err.message,true)}finally{button.disabled=false}
});
function addAnswer(style,text){const div=document.createElement("div");div.className=style;div.textContent=text;$("answers").append(div);$("answers").scrollTop=$("answers").scrollHeight;return div}
let asking=false;
async function ask(question){
 if(asking||!question.trim())return;showView("ask");asking=true;
 addAnswer("user-message",question);const answer=addAnswer("assistant-message","Checking match data…");$("askForm").querySelector("button").disabled=true;
 try{const result=await api(matchUrl+"/ask",{method:"POST",body:JSON.stringify({question})});answer.textContent=result.answer+(result.answerSource==="fallback"?" (Match data fallback)":"");status($("askError"),"")}
 catch(e){answer.textContent="Unable to answer right now.";status($("askError"),e.message,true)}finally{asking=false;$("askForm").querySelector("button").disabled=false}
}
$("askForm").addEventListener("submit",e=>{e.preventDefault();ask($("question").value);$("question").value=""});
document.querySelectorAll("[data-question]").forEach(b=>b.addEventListener("click",()=>ask(b.dataset.question)));
function authUI(){
 $("accountBtn").textContent=user?user.name+" · Sign out":"Sign in";$("adminPanel").hidden=user?.role!=="admin";renderPredictions();
}
function mode(signup){
 signupMode=signup;$("authTitle").textContent=signup?"Join Krikbuzz":"Welcome back";$("nameField").hidden=!signup;$("name").required=signup;
 $("authSubmit").textContent=signup?"Create account":"Sign in";$("authToggle").textContent=signup?"Already a fan? Sign in":"New fan? Create account";$("password").autocomplete=signup?"new-password":"current-password";status($("authError"),"");
}
async function authenticate(path,payload){
 $("authSubmit").disabled=true;status($("authError"),"Signing in…");
 try{let data=await api(path,{method:"POST",body:JSON.stringify(payload)});token=data.token;user=data.user;sessionStorage.setItem("krikbuzz-token",token);sessionStorage.setItem("krikbuzz-user",JSON.stringify(user));authDialog.close();$("authForm").reset();authUI();await loadPredictions()}
 catch(e){status($("authError"),e.message,true)}finally{$("authSubmit").disabled=false}
}
function clearSession(){token="";user=null;ownPredictions=[];sessionStorage.removeItem("krikbuzz-token");sessionStorage.removeItem("krikbuzz-user");authUI()}
$("accountBtn").onclick=()=>{if(user){clearSession()}else{mode(false);authDialog.showModal()}};
$("closeDialog").onclick=()=>authDialog.close();$("authToggle").onclick=()=>mode(!signupMode);
$("demoLogin").onclick=()=>authenticate("/api/auth/login",{email:"fan@example.test",password:"DemoFan123!"});
$("authForm").onsubmit=e=>{e.preventDefault();const body={email:$("email").value,password:$("password").value};if(signupMode)body.name=$("name").value;authenticate("/api/auth/"+(signupMode?"signup":"login"),body)};
$("simulateBtn").onclick=async()=>{try{await api(matchUrl+"/simulate",{method:"POST"});status($("adminStatus"),"Delivery simulated.")}catch(e){status($("adminStatus"),e.message,true)}};
function handleBall(b){
 if(b.seq<=lastSeq)return;
 if(b.seq!==lastSeq+1){status($("networkMessage"),"Detected a gap. Reconnecting to recover it…");socket?.close();return;}
 lastSeq=b.seq;state=b.score;balls.push(b);balls=balls.slice(-80);renderScore();renderBalls();
 if(reconnecting){status($("networkMessage"),"Recovered "+(lastSeq-replayFrom)+" delivery sequence(s) since reconnect.");}
 if((b.legal&&b.score.legalBalls%6===0||b.score.ended)&&!reconnecting)loadPredictions();
}
function connect(){
 clearTimeout(retry);if(paused)return;
 const protocol=location.protocol==="https:"?"wss:":"ws:";
 const ws=new WebSocket(protocol+"//"+location.host+"/ws?matchId=demo&since="+lastSeq);socket=ws;
 setConnection("Connecting",false);
 ws.onopen=()=>{if(socket!==ws)return;setConnection("Connected",true);refreshRanks();refreshChat();loadPredictions();if(reconnecting)status($("networkMessage"),"Reconnected from sequence #"+replayFrom+". Waiting for missed deliveries…")};
 ws.onmessage=e=>{if(socket!==ws)return;try{const d=JSON.parse(e.data);if(d.type==="history_reset"){socket=null;ws.close();lastSeq=0;state=null;balls=[];rankings=[];messages=[];ownPredictions=[];reconnecting=false;clearSession();status($("networkMessage"),"Server history was reset. Reloading the current match; old deliveries cannot be recovered.",true);start()}else if(d.type==="ball")handleBall(d);else if(d.type==="commentary"){const b=balls.find(x=>x.seq===d.seq);if(b){b.commentary=d.commentary;b.commentarySource=d.commentarySource;renderBalls()}}else if(d.type==="replay_complete"){if(reconnecting){status($("networkMessage"),"Recovered "+d.replayed+" missed deliveries, in order.");reconnecting=false;loadPredictions();refreshRanks();refreshChat()}}else if(d.type==="chat")pushChat(d.message);else if(d.type==="leaderboard"){rankings=d.leaderboard;renderRanks();loadPredictions()}}catch(err){status($("networkMessage"),"Unable to read live event.",true)}};
 ws.onclose=()=>{if(socket!==ws)return;setConnection(paused?"Offline test":"Reconnecting",false);if(!paused){if(!reconnecting){replayFrom=lastSeq;reconnecting=true}retry=setTimeout(connect,1200)}};
 ws.onerror=()=>ws.close();
}
$("netBtn").onclick=()=>{
 if(!paused){paused=true;clearTimeout(retry);reconnecting=true;replayFrom=lastSeq;socket?.close();setConnection("Offline test",false);$("netBtn").textContent="Reconnect";status($("networkMessage"),"Offline at sequence #"+lastSeq+". The server keeps simulating.");renderPredictions()}
 else{paused=false;$("netBtn").textContent="Test reconnect";connect();renderPredictions()}
};
async function start(){
 authUI();
 try{
  state=(await api("/api/matches")).matches[0];lastSeq=Math.max(0,state.seq-40);
  const result=await api(matchUrl+"/balls?since="+lastSeq);
  balls=result.balls.slice(-80);if(balls.length){lastSeq=balls.at(-1).seq;state=balls.at(-1).score}else lastSeq=state.seq;
  renderScore();renderBalls();connect();refreshRanks();refreshChat();loadPredictions();
  refreshAI();
 }catch(e){status($("networkMessage"),"Could not load live match. Retrying…",true);setTimeout(start,2000)}
}
async function refreshAI(){
 try{const c=await api("/api/config");$("aiBadge").textContent=!c.aiConfigured?"Fallback mode":c.aiLimits?.backoffSeconds>0?"AI quota cooldown · cached/fallback":c.aiMetrics?.cacheHits?"Cached AI commentary":c.aiMetrics?.commentary?"AI commentary active":c.aiMetrics?.failure?"AI unavailable · fallback":"LLM configured";}
 catch{$("aiBadge").textContent="AI status unavailable";}
}
setInterval(refreshAI,10000);
start();
