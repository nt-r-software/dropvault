const MAX_BYTES = 10 * 1024 * 1024;
const $ = (id) => document.getElementById(id);
const list = $("files");
const dateFormat = new Intl.DateTimeFormat("en", { dateStyle: "medium", timeStyle: "short" });
let nextCursor = null;
let uploading = false;

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} ${bytes === 1 ? "byte" : "bytes"}`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function setStatus(lines, isError = false) {
  $("status").classList.toggle("error", isError);
  $("status").replaceChildren(
    ...[lines].flat().map((line) => {
      const p = document.createElement("p");
      p.textContent = line;
      return p;
    }),
  );
}

async function request(url, options) {
  let response;
  try {
    response = await fetch(url, options);
  } catch {
    throw new Error("DropVault is not responding. Check that it is still running.");
  }
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new Error(typeof body.detail === "string" ? body.detail : "Something went wrong. Try again.");
  }
  return body;
}

// File names come from users: only ever insert them with textContent.
function fileRow(file) {
  const row = document.createElement("li");
  const name = document.createElement("span");
  name.className = "file-name";
  name.textContent = file.name;
  const details = document.createElement("span");
  details.className = "file-details";
  details.textContent = `${formatSize(file.size_bytes)}, ${dateFormat.format(new Date(file.uploaded_at))}`;
  const link = document.createElement("a");
  link.className = "button";
  link.href = `/api/files/${file.id}/download`;
  link.textContent = "Download";
  link.setAttribute("aria-label", `Download ${file.name}`);
  row.append(name, details, link);
  return row;
}

async function loadFiles({ append = false } = {}) {
  const query = append && nextCursor ? `?cursor=${nextCursor}` : "";
  const page = await request(`/api/files${query}`);
  const rows = page.files.map(fileRow);
  if (append) list.append(...rows);
  else list.replaceChildren(...rows);
  nextCursor = page.next_cursor;
  $("more").hidden = !nextCursor;
  $("empty").hidden = list.children.length > 0;
}

async function uploadFiles(files) {
  if (uploading || files.length === 0) return;
  uploading = true;
  $("picker").disabled = $("sample").disabled = true;
  $("drop").classList.add("busy");
  const errors = [];
  let done = 0;
  for (const [index, file] of files.entries()) {
    setStatus(`Uploading ${file.name} (${index + 1} of ${files.length})`);
    try {
      if (file.size > MAX_BYTES) throw new Error("Files can be up to 10 MB.");
      const form = new FormData();
      form.append("file", file);
      await request("/api/files", { method: "POST", body: form });
      done += 1;
    } catch (error) {
      errors.push(`${file.name} was not uploaded. ${error.message}`);
    }
  }
  const summary = done ? [done === 1 ? "1 file uploaded." : `${done} files uploaded.`] : [];
  try {
    if (done) await loadFiles();
  } catch (error) {
    errors.push(`The list could not be refreshed. ${error.message}`);
  }
  setStatus([...summary, ...errors], errors.length > 0);
  uploading = false;
  $("picker").disabled = $("sample").disabled = false;
  $("drop").classList.remove("busy");
}

$("picker").addEventListener("change", async (event) => {
  await uploadFiles([...event.target.files]);
  event.target.value = ""; // allow choosing the same file again
});

$("sample").addEventListener("click", () => {
  const stamp = new Date().toISOString().slice(0, 19).replaceAll(":", "-");
  const text = `This is a made-up DropVault file.\nCreated: ${stamp}\n`;
  uploadFiles([new File([text], `sample-${stamp}.txt`, { type: "text/plain" })]);
});

$("more").addEventListener("click", () => {
  loadFiles({ append: true }).catch((error) => setStatus(error.message, true));
});

// Accept drops anywhere, so a near miss does not make the browser open the file.
addEventListener("dragover", (event) => {
  event.preventDefault();
  $("drop").classList.add("over");
});
addEventListener("dragleave", (event) => {
  if (!event.relatedTarget) $("drop").classList.remove("over");
});
addEventListener("drop", (event) => {
  event.preventDefault();
  $("drop").classList.remove("over");
  uploadFiles([...event.dataTransfer.files]);
});

loadFiles().catch((error) => setStatus(error.message, true));
