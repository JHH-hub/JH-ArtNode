// background.js — Service Worker (v2.0: Extension-side Blob fetch + X-Gemini-Key + Bilingual & Palette cache)

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: "artnode-content",
    title: "📷 分析为内容图 (CONTENT)",
    contexts: ["image"],
  });
  chrome.contextMenus.create({
    id: "artnode-style",
    title: "🎨 分析为风格图 (STYLE)",
    contexts: ["image"],
  });
  chrome.contextMenus.create({ id: "artnode-sep", type: "separator", contexts: ["image"] });
  chrome.contextMenus.create({
    id: "artnode-open",
    title: "🖥 打开风格迁移工具",
    contexts: ["action"],
  });
});

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  if (info.menuItemId === "artnode-open") {
    const { serverUrl = "http://localhost:8765" } = await chrome.storage.local.get("serverUrl");
    chrome.tabs.create({ url: serverUrl });
    return;
  }
  const role = info.menuItemId === "artnode-content" ? "content" : "style";
  const imageUrl = info.srcUrl;
  if (!imageUrl) return;

  const stored = await chrome.storage.local.get(["artnode_queue", "artnode_lang"]);
  const queue = stored.artnode_queue || {};
  const lang = stored.artnode_lang || "zh";

  queue[role] = { url: imageUrl, status: "pending", prompt: "", zhPrompt: "", enPrompt: "", palette: [], dim: "" };
  await chrome.storage.local.set({ artnode_queue: queue });

  try {
    await chrome.tabs.sendMessage(tab.id, {
      type: "artnode_ANALYZE",
      role,
      imageUrl,
      lang,
    });
  } catch (e) {
    // content script unavailable on restricted pages
  }
});

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (msg.type === "artnode_DO_ANALYZE") {
    doAnalyze(msg.role, msg.imageUrl, msg.lang || "zh").then(sendResponse);
    return true;
  }
});

async function doAnalyze(role, imageUrl, lang) {
  const { serverUrl = "http://localhost:8765", geminiKey = "" } = await chrome.storage.local.get([
    "serverUrl",
    "geminiKey",
  ]);
  const baseUrl = serverUrl.replace(/\/$/, "");
  const headers = {};
  if (geminiKey.trim()) headers["X-Gemini-Key"] = geminiKey.trim();

  try {
    let resp = null;

    // Prefer extension-side fetch to bypass hotlink blocks and avoid SSRF
    try {
      const imgResp = await fetch(imageUrl);
      if (imgResp.ok) {
        const blob = await imgResp.blob();
        if (blob.type && blob.type.startsWith("image/")) {
          const fd = new FormData();
          fd.append("image", blob, "web_image.png");
          fd.append("role", role);
          fd.append("lang", lang);
          resp = await fetch(`${baseUrl}/analyze`, { method: "POST", headers, body: fd });
        }
      }
    } catch {
      // Fallback to SSRF-protected /analyze-url
    }

    if (!resp) {
      const fd = new FormData();
      fd.append("image_url", imageUrl);
      fd.append("role", role);
      fd.append("lang", lang);
      resp = await fetch(`${baseUrl}/analyze-url`, { method: "POST", headers, body: fd });
    }

    if (!resp.ok) {
      const err = await resp.json().catch(() => ({ detail: resp.statusText }));
      return { ok: false, error: err.detail || resp.statusText };
    }

    const data = await resp.json();
    const existing = await chrome.storage.local.get(["artnode_queue"]);
    const queue = existing.artnode_queue || {};
    queue[role] = {
      url: imageUrl,
      status: "done",
      prompt: data.final_prompt || "",
      zhPrompt: data.zh_prompt || data.final_prompt || "",
      enPrompt: data.en_prompt || data.final_prompt || "",
      palette: data.palette || [],
      dim: data.dimension_text || "",
    };
    await chrome.storage.local.set({ artnode_queue: queue });
    return { ok: true, ...data };
  } catch (e) {
    return { ok: false, error: e.message };
  }
}
