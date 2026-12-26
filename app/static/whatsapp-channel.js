const $=id=>document.getElementById(id);
async function api(path,options={}){
 const response=await fetch(path,{...options,headers:{
  "Content-Type":"application/json",
  "X-Newsroom-Key":$("wa-key").value.trim(),
  ...(options.headers||{})
 }});
 if(!response.ok)throw new Error("Request failed ("+response.status+"): "+(await response.text()).slice(0,500));
 return response.json();
}
async function loadChannelStatus(){
 try{
  const response=await fetch("/api/broadcast/whatsapp/channel-status",{cache:"no-store"});
  if(!response.ok)throw new Error("Channel link status unavailable");
  const status=await response.json();
  const link=$("wa-channel-link");
  if(status.channel_url){link.href=status.channel_url;link.hidden=false;}
  else{link.hidden=true;}
  $("wa-status").textContent=status.configured
   ?"234 News Channel link is configured. The final post still requires an authorised Channel administrator."
   :"Add the public 234 News WhatsApp Channel invite link to WHATSAPP_CHANNEL_URL to display the destination here.";
 }catch{
  $("wa-status").textContent="Channel status is unavailable. The copy-ready composer remains available after the API is deployed.";
 }
}
$("wa-form").addEventListener("submit",async event=>{
 event.preventDefault();
 const title=$("wa-title").value.trim(),summary=$("wa-summary").value.trim();
 const key=$("wa-key").value.trim();
 if(!key){$("wa-status").textContent="Enter the 234 News operator key to prepare the update.";return;}
 const related=[];
 for(const line of $("wa-related").value.split(/\r?\n/).map(x=>x.trim()).filter(Boolean)){
  const parts=line.split("|");
  if(parts.length<2){$("wa-status").textContent="Use one related link per line in the format: Label | https://...";return;}
  related.push({label:parts.shift().trim(),url:parts.join("|").trim()});
 }
 try{
  $("wa-generate").disabled=true;
  const result=await api("/api/broadcast/whatsapp/channel-draft",{method:"POST",body:JSON.stringify({
   title,summary,category:$("wa-category").value.trim()||null,
   article_url:$("wa-article").value.trim()||null,
   video_url:$("wa-video").value.trim()||null,
   related_links:related
  })});
  $("wa-output").value=result.body;
  $("wa-copy").disabled=false;
  $("wa-status").textContent=result.posting_instruction;
 }catch(error){$("wa-status").textContent=error.message;}
 finally{$("wa-generate").disabled=false;}
});
$("wa-copy").addEventListener("click",async()=>{
 const text=$("wa-output").value;
 if(!text)return;
 try{await navigator.clipboard.writeText(text);$("wa-status").textContent="Copied. Paste the update into the official 234 News WhatsApp Channel using an authorised admin account.";}
 catch{$("wa-output").focus();$("wa-output").select();$("wa-status").textContent="Select and copy the text, then paste it into WhatsApp as an authorised admin.";}
});
loadChannelStatus();