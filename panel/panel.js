// NeetClip — by @kizakixd (github.com/KiZakiXD · instagram @iamkizakixd · telegram @kizakixd)
const $ = id => document.getElementById(id);
async function sourceValue() {
  const file = $("file").files[0];
  if (!file) return $("source").value.trim();
  $("log").textContent = "uploading " + file.name + " ...";
  const res = await fetch("/api/upload", {method: "POST",
    headers: {"x-filename": file.name}, body: file});
  return (await res.json()).source;
}
$("go").onclick = async () => {
  $("results").innerHTML = "";
  const source = await sourceValue();
  if (!source) { $("log").textContent = "paste a link or pick a file first"; return; }
  const res = await fetch("/api/clip", {method: "POST",
    headers: {"content-type": "application/json"},
    body: JSON.stringify({source, count: +$("count").value,
      min: +$("min").value, max: +$("max").value, style: $("style").value,
      layout: $("layout").value, captions: $("captions").checked,
      mode: $("mode").value, quality: +$("quality").value,
      section: $("section").value.trim(), heading: +$("heading").value})});
  const {job} = await res.json();
  const timer = setInterval(async () => {
    const state = await (await fetch("/api/jobs/" + job)).json();
    $("log").textContent = (state.log || []).join("\n") +
      (state.error ? "\nerror: " + state.error : "");
    if (state.status === "done" || state.status === "error") {
      clearInterval(timer);
      if (state.result) { render(state.result); renderTranscript(state.result); }
    }
  }, 1200);
};
function render(result) {
  $("results").innerHTML = "<h2>Clips</h2>" + result.clips.map(c => `
    <div class="clip">
      <video controls src="/clips/${result.job}/${c.file}"></video>
      <div><h3>${c.title || "Clip " + c.index}</h3>
      <div class="mono">${c.start}s-${c.end}s · score ${c.score} ·
      ${(c.reasons || []).join(" · ")}</div>
      <p>${c.hook || ""}</p>
      <a href="/clips/${result.job}/${c.file}" download>download mp4</a> ·
      <a href="/clips/${result.job}/clip-${c.index}.srt" download>srt</a> ·
      <a href="/clips/${result.job}/clip-${c.index}.vtt" download>vtt</a>
      <div>rate: ${[1,2,3,4,5].map(n =>
        `<button class="star" onclick="rate('${result.job}',${c.index},${n},this)">${n}</button>`).join(" ")}</div>
      </div></div>`).join("");
}

async function rate(job, clip, stars, btn) {
  const res = await fetch("/api/rate", {method: "POST",
    headers: {"content-type": "application/json"},
    body: JSON.stringify({job, clip, stars})});
  const data = await res.json();
  btn.textContent = stars + " saved (" + data.total_ratings + " ratings" +
    (data.learning_active ? ", learning on" : "") + ")";
}

function renderTranscript(result) {
  const cues = result.transcript || [];
  if (!cues.length) return;
  $("transcript").hidden = false;
  const draw = q => { $("tlist").innerHTML = cues
    .filter(c => !q || c.text.toLowerCase().includes(q))
    .slice(0, 200)
    .map(c => `<div>${c.start}s&nbsp;&nbsp;${c.text}</div>`).join(""); };
  draw("");
  $("tsearch").oninput = e => draw(e.target.value.toLowerCase());
}
