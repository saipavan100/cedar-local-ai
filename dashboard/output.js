"use strict";

function outputNode(tag, className, value) {
    const node = document.createElement(tag);
    node.className = className;
    if (value !== undefined) node.textContent = value;
    return node;
}

function copyAction(label, text) {
    const button = outputNode("button", "copy-action", label);
    button.onclick = async () => {
        try {
            await navigator.clipboard.writeText(text);
            button.textContent = "Copied";
        } catch {
            button.textContent = "Select text to copy";
        }
        setTimeout(() => button.textContent = label, 1800);
    };
    return button;
}

function renderFiles(container, summary, paths) {
    const block = outputNode("section", "file-results");
    const title = summary.match(/^Found ([\d,]+) filename matches for "(.+?)" among ([\d,]+) files\./);
    if (title) {
        block.append(outputNode("strong","result-title",title[1] + (title[1]==="1" ? " match" : " matches") + " for “" + title[2] + "”"));
        summary = title[3] + " files checked. " + summary.slice(title[0].length).trim();
    }
    block.append(outputNode("div","result-meta",summary));
    container.replaceChildren(block);
    if (!paths.length) return;
    const filter = outputNode("input","file-filter");
    filter.type = "search";
    filter.placeholder = "Filter filenames or folders";
    filter.setAttribute("aria-label",filter.placeholder);
    if (paths.length > 5) block.append(filter);
    const rows = outputNode("div","file-rows");
    const more = outputNode("button","more-files","Show more");
    const count = outputNode("span","result-meta");
    const bar = outputNode("div","row");
    bar.append(count,more);
    block.append(rows,bar);
    let limit = 5;
    function draw() {
        const list = paths.filter(path => path.toLowerCase().includes(filter.value.trim().toLowerCase()));
        rows.replaceChildren();
        for (const path of list.slice(0,limit)) {
            const index = Math.max(path.lastIndexOf("\\"),path.lastIndexOf("/"));
            const row = outputNode("div","file-row");
            const detail = outputNode("details","file-details");
            const heading = outputNode("summary","file-name",path.slice(index+1));
            heading.title = path;
            const folder = outputNode("div","folder-name",path.slice(0,index));
            folder.title = path;
            detail.append(heading,outputNode("div","full-path",path));
            const left = outputNode("div","file-label");
            left.append(detail,folder);
            row.append(left,copyAction("Copy path",path));
            rows.append(row);
        }
        count.textContent = "Showing " + Math.min(limit,list.length) + " of " + list.length;
        more.hidden = limit >= list.length;
    }
    filter.oninput = () => { limit=5; draw(); };
    more.onclick = () => { limit+=10; draw(); };
    draw();
}

function renderAnswer(container, text) {
    const lines = text.split(/\r?\n/);
    if (/^Found [\d,]+ filename matches for /.test(lines[0]) &&
        lines.slice(1).every(line => /^[a-z]:[\\/]/i.test(line))) {
        renderFiles(container,lines[0],lines.slice(1));
        return;
    }
    container.replaceChildren();
    let code = null;
    for (const line of lines) {
        if (line.startsWith("\x60\x60\x60")) {
            if (code) {
                container.append(copyAction("Copy code",code.textContent));
                code = null;
            } else {
                code = outputNode("pre","answer-code");
                container.append(code);
            }
        } else if (code) {
            code.textContent += line + "\n";
        } else {
            if (/^https:\/\/easychair\.org\/publications\/paper\/[\w-]+$/.test(line)) {
                const link=outputNode("a","paper-link","View paper on EasyChair");
                link.href=line;
                link.target="_blank";
                link.rel="noopener noreferrer";
                container.append(link);
                continue;
            }
            const heading = /^#{1,4} /.test(line);
            const el = outputNode(heading?"h4":"div","answer-line");
            for (const part of line.replace(/^#{1,4} /,"").split(/(\*\*[^*]+\*\*|\x60[^\x60]+\x60)/)) {
                if (/^\*\*[^*]+\*\*$/.test(part)) el.append(outputNode("strong","",part.slice(2,-2)));
                else if (/^\x60[^\x60]+\x60$/.test(part)) el.append(outputNode("code","",part.slice(1,-1)));
                else el.append(document.createTextNode(part));
            }
            container.append(el);
        }
    }
}
