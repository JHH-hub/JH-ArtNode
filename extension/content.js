// content.js — Shadow DOM isolated floating analyzer (XSS-safe DOM APIs, bilingual toggle, palette bar)

(function () {
  if (window.__artnode_injected) return;
  window.__artnode_injected = true;

  let hostEl = null;

  chrome.runtime.onMessage.addListener((msg) => {
    if (msg.type === "artnode_ANALYZE") {
      showPanel(msg.role, msg.imageUrl, msg.lang || "zh");
    }
  });

  function buildMergeText(cp, sp, lang) {
    const cleanC = (cp || "").replace(/[。.]+$/, "").trim();
    const cleanS = (sp || "").replace(/[。.]+$/, "").trim();
    if (lang === "en") {
      return `${cleanC}, rendered in the following style: ${cleanS}. Preserve the original composition, subject identity, camera angle and spatial layout from the content reference. Apply only the art style, color, lighting and texture from the style reference. Do not change what objects appear in the image — only how they look.`;
    }
    return `${cleanC}，呈现为以下风格：${cleanS}。保留参考原图的构图、主体身份、相机角度与空间布局；仅应用参考风格图的美术风格、配色、光影与质感。不要改变画面中出现的物体——只改变它们的呈现方式。`;
  }

  function showPanel(role, imageUrl, initLang) {
    if (hostEl) hostEl.remove();

    hostEl = document.createElement("div");
    hostEl.id = "__artnode_host";
    hostEl.style.cssText = "position:fixed;bottom:24px;right:24px;z-index:2147483647;";

    const shadow = hostEl.attachShadow({ mode: "open" });

    const styleEl = document.createElement("style");
    styleEl.textContent = `
      @keyframes slideIn { from { opacity:0; transform:translateY(16px); } to { opacity:1; transform:translateY(0); } }
      .panel {
        width: 350px; background: #16171f; border: 1px solid #2c2f40; border-radius: 14px;
        padding: 15px; font-family: 'Inter','PingFang SC',sans-serif; color: #ececf4;
        box-shadow: 0 10px 42px rgba(0,0,0,.65); animation: slideIn .22s ease; box-sizing: border-box;
      }
      .hdr { display:flex; align-items:center; gap:8px; margin-bottom:10px; font-size:13px; }
      .hdr-title { font-weight:700; }
      .close-btn {
        margin-left:auto; background:transparent; border:none; color:#7c809e;
        font-size:15px; cursor:pointer; padding:2px 6px; border-radius:5px;
      }
      .close-btn:hover { color:#ececf4; }
      .lang-btn {
        background:#262836; color:#ececf4; border:1px solid #2c2f40;
        border-radius:5px; font-size:10px; padding:2px 7px; cursor:pointer; font-weight:600;
      }
      .thumb { max-width:100%; max-height:115px; border-radius:8px; object-fit:contain; display:block; margin-bottom:8px; }
      .status { font-size:12px; color:#7c809e; margin-bottom:8px; }
      .palette-bar { display:flex; height:14px; border-radius:4px; overflow:hidden; margin:6px 0 8px; border:1px solid #2c2f40; }
      .palette-swatch { cursor:pointer; }
      .prompt-box {
        font-size:12.5px; line-height:1.6; margin-bottom:10px; white-space:pre-wrap;
        word-break:break-word; max-height:130px; overflow-y:auto; background:#1e202b;
        padding:8px 10px; border-radius:8px; border:1px solid #2c2f40;
      }
      .btn-row { display:flex; gap:6px; flex-wrap:wrap; }
      .btn {
        border:none; border-radius:7px; padding:6px 11px; cursor:pointer;
        font-size:11.5px; font-weight:600; transition:opacity .15s;
      }
      .btn:hover { opacity:.86; }
      .merged-box {
        margin-top:10px; font-size:12px; line-height:1.55; white-space:pre-wrap;
        word-break:break-word; color:#a78bfa; background:#1e202b; padding:8px 10px;
        border-radius:8px; border:1px solid #2c2f40; max-height:110px; overflow-y:auto;
      }
    `;
    shadow.appendChild(styleEl);

    const panel = document.createElement("div");
    panel.className = "panel";

    // Header
    const hdr = document.createElement("div");
    hdr.className = "hdr";
    const iconSpan = document.createElement("span");
    iconSpan.textContent = role === "content" ? "📷" : "🎨";
    const titleSpan = document.createElement("span");
    titleSpan.className = "hdr-title";
    titleSpan.textContent = role === "content" ? "内容图 CONTENT" : "风格图 STYLE";
    titleSpan.style.color = role === "content" ? "#60a5fa" : "#c084fc";

    let curLang = initLang === "en" ? "en" : "zh";
    const langToggle = document.createElement("button");
    langToggle.className = "lang-btn";
    langToggle.textContent = curLang.toUpperCase();

    const closeBtn = document.createElement("button");
    closeBtn.className = "close-btn";
    closeBtn.textContent = "✕";
    closeBtn.onclick = () => hostEl.remove();

    hdr.append(iconSpan, titleSpan, langToggle, closeBtn);

    // Safe image preview via DOM property
    const imgEl = document.createElement("img");
    imgEl.className = "thumb";
    imgEl.src = imageUrl;
    imgEl.alt = "preview";

    const statusEl = document.createElement("div");
    statusEl.className = "status";
    statusEl.textContent = "⏳ 正在分析…";

    const paletteEl = document.createElement("div");
    const resultWrap = document.createElement("div");
    resultWrap.style.display = "none";

    const promptBox = document.createElement("div");
    promptBox.className = "prompt-box";

    const btnRow = document.createElement("div");
    btnRow.className = "btn-row";

    const copyBtn = mkBtn("📋 复制", "#7c6ef5", "#fff");
    const setCBtn = mkBtn("设为内容", "#1d3a5f", "#60a5fa");
    const setSBtn = mkBtn("设为风格", "#2d1a47", "#c084fc");
    const mergeBtn = mkBtn("⚡ 合并", "#166534", "#4ade80");
    btnRow.append(copyBtn, setCBtn, setSBtn, mergeBtn);

    const mergeWrap = document.createElement("div");
    mergeWrap.style.display = "none";
    const mergedBox = document.createElement("div");
    mergedBox.className = "merged-box";
    const copyMergedBtn = mkBtn("📋 复制合并词", "#7c6ef5", "#fff");
    copyMergedBtn.style.marginTop = "6px";
    mergeWrap.append(mergedBox, copyMergedBtn);

    resultWrap.append(promptBox, btnRow, mergeWrap);
    panel.append(hdr, imgEl, statusEl, paletteEl, resultWrap);
    shadow.appendChild(panel);
    document.body.appendChild(hostEl);

    let resultData = { zhPrompt: "", enPrompt: "", palette: [] };

    function renderActivePrompt() {
      const p = curLang === "zh" ? resultData.zhPrompt : resultData.enPrompt;
      promptBox.textContent = p || "（未提取到 prompt）";
      langToggle.textContent = curLang.toUpperCase();
    }

    langToggle.onclick = () => {
      curLang = curLang === "zh" ? "en" : "zh";
      renderActivePrompt();
    };

    copyBtn.onclick = async () => {
      const txt = curLang === "zh" ? resultData.zhPrompt : resultData.enPrompt;
      await navigator.clipboard.writeText(txt || "");
      showTip(copyBtn, "已复制!");
    };

    const saveAsRole = async (targetRole, btn) => {
      const res = await chrome.storage.local.get(["artnode_queue"]);
      const q = res.artnode_queue || {};
      q[targetRole] = {
        url: imageUrl,
        status: "done",
        prompt: curLang === "zh" ? resultData.zhPrompt : resultData.enPrompt,
        zhPrompt: resultData.zhPrompt,
        enPrompt: resultData.enPrompt,
        palette: resultData.palette,
        dim: "",
      };
      await chrome.storage.local.set({ artnode_queue: q });
      showTip(btn, "已设置!");
    };

    setCBtn.onclick = () => saveAsRole("content", setCBtn);
    setSBtn.onclick = () => saveAsRole("style", setSBtn);

    mergeBtn.onclick = async () => {
      const res = await chrome.storage.local.get(["artnode_queue"]);
      const q = res.artnode_queue || {};
      const cp = curLang === "zh" ? (q.content?.zhPrompt || q.content?.prompt) : (q.content?.enPrompt || q.content?.prompt);
      const sp = curLang === "zh" ? (q.style?.zhPrompt || q.style?.prompt) : (q.style?.enPrompt || q.style?.prompt);
      if (!cp || !sp) {
        showTip(mergeBtn, "需先设两图!");
        return;
      }
      mergedBox.textContent = buildMergeText(cp, sp, curLang);
      mergeWrap.style.display = "block";
    };

    copyMergedBtn.onclick = async () => {
      await navigator.clipboard.writeText(mergedBox.textContent || "");
      showTip(copyMergedBtn, "已复制!");
    };

    chrome.runtime.sendMessage(
      { type: "artnode_DO_ANALYZE", role, imageUrl, lang: curLang },
      (res) => {
        if (!res || !res.ok) {
          statusEl.textContent = "❌ 分析失败: " + (res?.error || "未知错误");
          statusEl.style.color = "#f87171";
          return;
        }
        statusEl.textContent = "✅ 分析完成";
        statusEl.style.color = "#4ade80";
        resultData = {
          zhPrompt: res.zh_prompt || res.final_prompt || "",
          enPrompt: res.en_prompt || res.final_prompt || "",
          palette: res.palette || [],
        };

        if (resultData.palette.length) {
          paletteEl.className = "palette-bar";
          resultData.palette.forEach((c) => {
            const sw = document.createElement("div");
            sw.className = "palette-swatch";
            sw.style.background = c.hex;
            sw.style.flex = String(Math.max(4, Math.round((c.ratio || 0.1) * 100)));
            sw.title = `${c.hex} - 点击复制`;
            sw.onclick = () => navigator.clipboard.writeText(c.hex);
            paletteEl.appendChild(sw);
          });
        }

        renderActivePrompt();
        resultWrap.style.display = "block";
      }
    );
  }

  function mkBtn(label, bg, color) {
    const b = document.createElement("button");
    b.className = "btn";
    b.textContent = label;
    b.style.background = bg;
    b.style.color = color;
    return b;
  }

  function showTip(btn, msg) {
    const orig = btn.textContent;
    btn.textContent = msg;
    setTimeout(() => (btn.textContent = orig), 1400);
  }
})();
