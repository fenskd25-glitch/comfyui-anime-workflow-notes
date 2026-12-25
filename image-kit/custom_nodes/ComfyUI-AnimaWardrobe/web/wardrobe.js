import { app } from "../../scripts/app.js";

const storeKey = "anima.wardrobe.design.v1";
const types = new Set(["AnimaWardrobe06", "AnimaWardrobe09"]);
const designMode = "指定穿搭";
const widgetFields = node => node.widgets.filter(w =>
    w.name !== "mode" && (w.type === "combo" || w.name === "detail")
);

app.registerExtension({
    name: "local.anima.wardrobe",
    async beforeRegisterNodeDef(Node, nodeData) {
        if (!types.has(nodeData.name)) return;
        const created = Node.prototype.onNodeCreated;
        Node.prototype.onNodeCreated = function (...args) {
            const result = created?.apply(this, args);
            const info = document.createElement("div");
            info.style.cssText = "box-sizing:border-box;width:100%;height:100%;padding:8px 12px;background:#18232c;color:#dae7ee;border-radius:6px;overflow:auto;font:14px/1.5 'Microsoft YaHei UI',sans-serif;white-space:pre-wrap;overflow-wrap:anywhere;user-select:text;";
            this.outfitInfo = info;
            const show = text => {info.textContent = text; this.setDirtyCanvas(true, true);};
            const save = () => {
                const values = Object.fromEntries(widgetFields(this).map(w => [w.name,w.value]));
                localStorage.setItem(storeKey, JSON.stringify(values));
                show("已存入本机共用穿搭。打开另一张工作流，点「套用共用穿搭」即可使用。");
            };
            const restore = () => {
                const raw = localStorage.getItem(storeKey);
                if (!raw) return show("还没有共用穿搭。先选好款式和颜色，点「保存这套穿搭」。");
                const values = JSON.parse(raw);
                const mode = this.widgets.find(w => w.name === "mode");
                for (const widget of [...widgetFields(this), mode]) {
                    const value = widget === mode ? designMode : values[widget.name];
                    if (value === undefined) continue;
                    widget.value = value;
                    widget.callback?.(value);
                }
                this.graph?.change();
                show("已套用共用穿搭，服装处理已切换到「指定穿搭」。左右以人物自身为准。");
            };
            this.addWidget("button", "保存这套穿搭 · 06 和 09 共用", null, save, {serialize:false});
            this.addWidget("button", "套用共用穿搭", null, restore, {serialize:false});
            this.addDOMWidget("outfit_report","ANIMA_WEAR_INFO",info,{
                serialize:false, hideOnZoom:false, getMinHeight:()=>108,
            });
            show(nodeData.name === "AnimaWardrobe09"
                ? "在「更换人物」下使用。先选「只识别原衣」运行一次，在这里查看左右袖口和候选款式。改色只用配色项。"
                : "选择「指定穿搭」后生效。标准和 2K 共用这套设置。左右按人物自身计算，右臂默认跟随左臂。");
            return result;
        };
        const executed = Node.prototype.onExecuted;
        Node.prototype.onExecuted = function (message) {
            executed?.apply(this, arguments);
            if (message?.text && this.outfitInfo) {
                this.outfitInfo.textContent = Array.isArray(message.text) ? message.text.join("\n") : message.text;
            }
        };
    },
});
