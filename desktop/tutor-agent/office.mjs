// Bridge the upstream Office Skill and registered tools into a Pi turn.
import { randomUUID } from "node:crypto";
import { readFileSync } from "node:fs";
import { stat, unlink } from "node:fs/promises";
import { createRequire } from "node:module";
import { dirname, extname, join } from "node:path";

const require = createRequire(import.meta.url);
const provider = "@huiliyi37/dsh-office";
const limit = 20 * 1024 * 1024;
const extensions = {pptx:".pptx", docx:".docx", xlsx:".xlsx", pdf:".pdf"};
const writers = {
    pptx_create:"destination_path", docx_create:"destination_path", pdf_create:"destination_path",
    xlsx_write:"file_path", xlsx_edit:"output_path", pptx_edit:"output_path", pdf_merge:"output_path",
};
const editors = new Set(["xlsx_edit","pptx_edit"]);
const readers = new Set(["xlsx_read","xlsx_recalc","xlsx_audit","pdf_read","pptx_read","docx_read"]);
let loaded;

async function loadPackage() {
    const {apply} = await import(provider);
    const definitions = [];
    apply({tools:{register(definition) {definitions.push(definition); return ()=>{};}}});
    const folder = dirname(require.resolve(provider + "/package.json"));
    const skill = readFileSync(join(folder, "skills", "dsh-office", "SKILL.md"), "utf8");
    return {definitions, skill};
}

function fileName(name, suffix) {
    if (typeof name !== "string" || name.length > 140 || name !== name.trim()
        || /[<>:"/\\|?*\u0000-\u001f]/u.test(name) || name.startsWith(".")
        || /^(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\.|$)/iu.test(name)
        || extname(name).toLowerCase() !== suffix) {
        throw Error("请使用带正确扩展名的文件名，不要填写路径。");
    }
    return name;
}

export function officeToolSubject(tool, args) {
    const field = Object.hasOwn(writers, tool) ? writers[tool] : readers.has(tool) ? "file_path" : null;
    if (!field) return;
    try {
        return fileName(args?.[field], extensions[tool.split("_")[0]]);
    } catch {
        return;
    }
}

export async function officeFor(input) {
    const {definitions, skill} = await (loaded ??= loadPackage().catch(error=>{loaded=null; throw error;}));
    const local = new Map(input.sources.map(file=>[file.alias, file.path]));
    const created = new Map();
    const read = (name, accepted) => {
        const path = local.get(name);
        if (!path || !accepted.includes(extname(name).toLowerCase())) {
            throw Error("请填写当前对话附件或工具已生成的文件名。");
        }
        return path;
    };
    const tools = definitions.filter(({name}) => Object.hasOwn(writers,name) || readers.has(name))
        .map(definition => {
            const {name} = definition;
            const suffix = extensions[name.split("_")[0]];
            const target = writers[name];
            const parameters = structuredClone(definition.parameters);
            if (editors.has(name)) parameters.required.push(target);
            return {
                name, label:name, parameters,
                description:definition.description + " 文件参数使用当前对话中的文件名，不填绝对路径。",
                execute:async (_id, args, signal) => {
                    const actual = {...args};
                    let path, title, id;
                    const translations = new Map();
                    function resolve(name, suffixes) {
                        const path = read(name, suffixes);
                        translations.set(path, name);
                        return path;
                    }
                    function clean(message) {
                        for (const [path, name] of translations) message = message.replaceAll(path, name);
                        return message;
                    }
                    try {
                        if (signal?.aborted) throw Error("已停止。");
                        if (readers.has(name) || editors.has(name)) actual.file_path = resolve(args.file_path, [suffix]);
                        if (name==="pdf_merge") actual.files = args.files.map(file=>resolve(file, [suffix]));
                        if (name==="pptx_create") {
                            if (!args.slides.length || args.slides.length > 30) throw Error("单份演示文稿请提供 1 至 30 页。");
                            actual.slides = args.slides.map(slide=>slide.image ?
                                {...slide, image:resolve(slide.image, [".png",".jpg",".jpeg"])} : slide);
                        }
                        if (target) {
                            title = fileName(args[target], suffix);
                            if (!created.has(title) && created.size >= 12) throw Error("本轮生成文件已达 12 份。");
                            id = randomUUID().replaceAll("-", "");
                            path = join(input.directory, id, title);
                            actual[target] = path;
                            translations.set(path, title);
                        }
                        const result = await definition.execute(actual, {});
                        if (signal?.aborted) throw Error("已停止。");
                        let content = clean(String(result.content ?? ""));
                        if (target) {
                            const file = await stat(path).catch(error=>{
                                if (error.code!=="ENOENT") throw error;
                            });
                            if (!file && editors.has(name)) return toolResult(content, {summary:"未找到需要修改的文本"});
                            if (!file?.isFile() || !file.size || file.size > limit) throw Error("生成文件大小不符合要求。");
                            local.set(title, path);
                            created.set(title, {id,name:title});
                        }
                        if (content.length > 8500) content = content.slice(0,8500) + "\n[结果已截断]";
                        const flagged = name==="xlsx_recalc" && /status:\s*errors_found/.test(content);
                        return toolResult(content, {isError:flagged, summary:flagged?"发现需要修正的公式":title,
                            subject:!title && typeof args.file_path==="string"?args.file_path:undefined});
                    } catch (error) {
                        if (path) await unlink(path).catch(()=>{});
                        const message = clean(String(error?.message || "办公工具执行失败。")).slice(0,280);
                        return toolResult(message, {isError:true,summary:message});
                    }
                },
            };
        });
    return {tools, skill, created};
}

function toolResult(text, details) {
    return {content:[{type:"text",text}],details};
}
