const manifest = {"name":"边狱公司汉化"};
const API_VERSION = 3;
const internalAPIConnection = window.__DECKY_SECRET_INTERNALS_DO_NOT_USE_OR_YOU_WILL_BE_FIRED_deckyLoaderAPIInit;
if (!internalAPIConnection) {
    throw new Error('[@decky/api]: Failed to connect to the loader as as the loader API was not initialized. This is likely a bug in Decky Loader.');
}
let api;
try {
    api = internalAPIConnection.connect(API_VERSION, manifest.name);
}
catch {
    api = internalAPIConnection.connect(1, manifest.name);
    console.warn(`[@decky/api] Requested API version ${API_VERSION} but the running loader only supports version 1. Some features may not work.`);
}
if (api._version != API_VERSION) {
    console.warn(`[@decky/api] Requested API version ${API_VERSION} but the running loader only supports version ${api._version}. Some features may not work.`);
}
const callable = api.callable;
const addEventListener = api.addEventListener;
const removeEventListener = api.removeEventListener;
const toaster = api.toaster;
const definePlugin = (fn) => {
    return (...args) => {
        return fn(...args);
    };
};

var DefaultContext = {
  color: undefined,
  size: undefined,
  className: undefined,
  style: undefined,
  attr: undefined
};
var IconContext = SP_REACT.createContext && /*#__PURE__*/SP_REACT.createContext(DefaultContext);

var _excluded = ["attr", "size", "title"];
function _objectWithoutProperties(e, t) { if (null == e) return {}; var o, r, i = _objectWithoutPropertiesLoose(e, t); if (Object.getOwnPropertySymbols) { var n = Object.getOwnPropertySymbols(e); for (r = 0; r < n.length; r++) o = n[r], -1 === t.indexOf(o) && {}.propertyIsEnumerable.call(e, o) && (i[o] = e[o]); } return i; }
function _objectWithoutPropertiesLoose(r, e) { if (null == r) return {}; var t = {}; for (var n in r) if ({}.hasOwnProperty.call(r, n)) { if (-1 !== e.indexOf(n)) continue; t[n] = r[n]; } return t; }
function _extends() { return _extends = Object.assign ? Object.assign.bind() : function (n) { for (var e = 1; e < arguments.length; e++) { var t = arguments[e]; for (var r in t) ({}).hasOwnProperty.call(t, r) && (n[r] = t[r]); } return n; }, _extends.apply(null, arguments); }
function ownKeys(e, r) { var t = Object.keys(e); if (Object.getOwnPropertySymbols) { var o = Object.getOwnPropertySymbols(e); r && (o = o.filter(function (r) { return Object.getOwnPropertyDescriptor(e, r).enumerable; })), t.push.apply(t, o); } return t; }
function _objectSpread(e) { for (var r = 1; r < arguments.length; r++) { var t = null != arguments[r] ? arguments[r] : {}; r % 2 ? ownKeys(Object(t), true).forEach(function (r) { _defineProperty(e, r, t[r]); }) : Object.getOwnPropertyDescriptors ? Object.defineProperties(e, Object.getOwnPropertyDescriptors(t)) : ownKeys(Object(t)).forEach(function (r) { Object.defineProperty(e, r, Object.getOwnPropertyDescriptor(t, r)); }); } return e; }
function _defineProperty(e, r, t) { return (r = _toPropertyKey(r)) in e ? Object.defineProperty(e, r, { value: t, enumerable: true, configurable: true, writable: true }) : e[r] = t, e; }
function _toPropertyKey(t) { var i = _toPrimitive(t, "string"); return "symbol" == typeof i ? i : i + ""; }
function _toPrimitive(t, r) { if ("object" != typeof t || !t) return t; var e = t[Symbol.toPrimitive]; if (void 0 !== e) { var i = e.call(t, r); if ("object" != typeof i) return i; throw new TypeError("@@toPrimitive must return a primitive value."); } return ("string" === r ? String : Number)(t); }
function Tree2Element(tree) {
  return tree && tree.map((node, i) => /*#__PURE__*/SP_REACT.createElement(node.tag, _objectSpread({
    key: i
  }, node.attr), Tree2Element(node.child)));
}
function GenIcon(data) {
  return props => /*#__PURE__*/SP_REACT.createElement(IconBase, _extends({
    attr: _objectSpread({}, data.attr)
  }, props), Tree2Element(data.child));
}
function IconBase(props) {
  var elem = conf => {
    var attr = props.attr,
      size = props.size,
      title = props.title,
      svgProps = _objectWithoutProperties(props, _excluded);
    var computedSize = size || conf.size || "1em";
    var className;
    if (conf.className) className = conf.className;
    if (props.className) className = (className ? className + " " : "") + props.className;
    return /*#__PURE__*/SP_REACT.createElement("svg", _extends({
      stroke: "currentColor",
      fill: "currentColor",
      strokeWidth: "0"
    }, conf.attr, attr, svgProps, {
      className: className,
      style: _objectSpread(_objectSpread({
        color: props.color || conf.color
      }, conf.style), props.style),
      height: computedSize,
      width: computedSize,
      xmlns: "http://www.w3.org/2000/svg"
    }), title && /*#__PURE__*/SP_REACT.createElement("title", null, title), props.children);
  };
  return IconContext !== undefined ? /*#__PURE__*/SP_REACT.createElement(IconContext.Consumer, null, conf => elem(conf)) : elem(DefaultContext);
}

// THIS FILE IS AUTO GENERATED
function FaLanguage (props) {
  return GenIcon({"attr":{"viewBox":"0 0 640 512"},"child":[{"tag":"path","attr":{"d":"M152.1 236.2c-3.5-12.1-7.8-33.2-7.8-33.2h-.5s-4.3 21.1-7.8 33.2l-11.1 37.5H163zM616 96H336v320h280c13.3 0 24-10.7 24-24V120c0-13.3-10.7-24-24-24zm-24 120c0 6.6-5.4 12-12 12h-11.4c-6.9 23.6-21.7 47.4-42.7 69.9 8.4 6.4 17.1 12.5 26.1 18 5.5 3.4 7.3 10.5 4.1 16.2l-7.9 13.9c-3.4 5.9-10.9 7.8-16.7 4.3-12.6-7.8-24.5-16.1-35.4-24.9-10.9 8.7-22.7 17.1-35.4 24.9-5.8 3.5-13.3 1.6-16.7-4.3l-7.9-13.9c-3.2-5.6-1.4-12.8 4.2-16.2 9.3-5.7 18-11.7 26.1-18-7.9-8.4-14.9-17-21-25.7-4-5.7-2.2-13.6 3.7-17.1l6.5-3.9 7.3-4.3c5.4-3.2 12.4-1.7 16 3.4 5 7 10.8 14 17.4 20.9 13.5-14.2 23.8-28.9 30-43.2H412c-6.6 0-12-5.4-12-12v-16c0-6.6 5.4-12 12-12h64v-16c0-6.6 5.4-12 12-12h16c6.6 0 12 5.4 12 12v16h64c6.6 0 12 5.4 12 12zM0 120v272c0 13.3 10.7 24 24 24h280V96H24c-13.3 0-24 10.7-24 24zm58.9 216.1L116.4 167c1.7-4.9 6.2-8.1 11.4-8.1h32.5c5.1 0 9.7 3.3 11.4 8.1l57.5 169.1c2.6 7.8-3.1 15.9-11.4 15.9h-22.9a12 12 0 0 1-11.5-8.6l-9.4-31.9h-60.2l-9.1 31.8c-1.5 5.1-6.2 8.7-11.5 8.7H70.3c-8.2 0-14-8.1-11.4-15.9z"},"child":[]}]})(props);
}

// ---- 后端 callable 声明 (汉化) ----------------------------------------
const getStatus = callable("get_status");
const locate = callable("locate");
const install = callable("install");
const uninstall = callable("uninstall");
// ---- 后端 callable 声明 (玻璃窗 / 更新) --------------------------------
const getGlasswinStatus = callable("get_glasswin_status");
const glasswinDeploy = callable("glasswin_deploy");
const glasswinInject = callable("glasswin_inject");
const glasswinUninject = callable("glasswin_uninject");
const checkUpdate = callable("check_update");
const doUpdate = callable("do_update");
function useProgress() {
    const [stage, setStage] = SP_REACT.useState("");
    SP_REACT.useEffect(() => {
        const onProgress = (e) => {
            const detail = e.detail;
            if (detail)
                setStage(detail.stage);
        };
        window.addEventListener("limbuscn-progress", onProgress);
        return () => window.removeEventListener("limbuscn-progress", onProgress);
    }, []);
    return { stage, setStage };
}
function HanhuaTab({ busy, setBusy, stage, setStage, refresh }) {
    const [status, setStatus] = SP_REACT.useState(null);
    const load = async () => {
        const s = await getStatus();
        setStatus(s);
        return s;
    };
    SP_REACT.useEffect(() => {
        load();
    }, []);
    const onInstall = async (force) => {
        setBusy(true);
        setStage("准备中...");
        try {
            const r = await install(force);
            toaster.toast({ title: r.ok ? "汉化安装完成" : "安装失败", body: r.message });
        }
        finally {
            setBusy(false);
            setStage("");
            await load();
            await refresh();
        }
    };
    const onUninstall = async () => {
        setBusy(true);
        setStage("准备中...");
        try {
            const r = await uninstall();
            toaster.toast({ title: r.ok ? "汉化卸载完成" : "卸载失败", body: r.message });
        }
        finally {
            setBusy(false);
            setStage("");
            await load();
            await refresh();
        }
    };
    const installed = status?.installed ?? false;
    const upToDate = installed &&
        !!status?.version &&
        !!status?.latest_version &&
        Number(status.latest_version) === status.version;
    return (SP_JSX.jsxs("div", { children: [SP_JSX.jsxs(DFL.PanelSection, { title: "\u96F6\u534F\u4F1A\u6C49\u5316 (\u8FB9\u72F1\u516C\u53F8)", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.Field, { label: "\u6E38\u620F\u76EE\u5F55", description: status?.game_dir || (status?.found === false ? "未找到" : "检测中...") }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.Field, { label: "\u5B89\u88C5\u72B6\u6001", description: installed ? `已安装, 本地版本 ${status?.version}` : "未安装" }) }), installed && (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.Field, { label: "\u6700\u65B0\u7248\u672C", description: status?.latest_version || "未知" }) })), busy && (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs("div", { style: { display: "flex", alignItems: "center", gap: "8px" }, children: [SP_JSX.jsx(DFL.Spinner, {}), SP_JSX.jsx("span", { children: stage })] }) })), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy || !status?.found, onClick: () => onInstall(false), children: installed ? (upToDate ? "已是最新版本" : "更新汉化") : "安装汉化" }) }), installed && (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: () => onInstall(true), children: "\u5F3A\u5236\u91CD\u88C5" }) })), installed && (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: onUninstall, children: "\u5378\u8F7D\u6C49\u5316" }) })), !status?.found && (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: async () => {
                                const r = await locate();
                                toaster.toast({
                                    title: r.found ? "已找到游戏" : "仍未找到",
                                    body: r.game_dir || "请确认已通过 Steam 安装 Limbus Company",
                                });
                                await load();
                            }, children: "\u91CD\u65B0\u68C0\u6D4B\u6E38\u620F" }) }))] }), SP_JSX.jsxs(DFL.PanelSection, { title: "\u4F7F\u7528\u8BF4\u660E", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx("div", { className: DFL.staticClasses.PanelSectionTitle, children: "\u5B89\u88C5\u5B8C\u6210\u540E, \u8FDB\u5165\u6E38\u620F, \u5728\u767B\u5F55\u9875\u5DE6\u4E0B\u89D2\u70B9\u51FB\u8BED\u8A00\u6309\u94AE, \u9009\u62E9 LLC_zh-CN \u5373\u53EF\u542F\u7528\u6C49\u5316\u3002" }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx("div", { className: DFL.staticClasses.PanelSectionTitle, children: "\u6C49\u5316\u8D44\u6E90\u7531\u96F6\u534F\u4F1A (LocalizeLimbusCompany) \u63D0\u4F9B, \u672C\u63D2\u4EF6\u4EC5\u8D1F\u8D23\u4E0B\u8F7D\u4E0E\u5B89\u88C5\u3002" }) })] })] }));
}
function GlasswinTab({ busy, setBusy, stage, setStage }) {
    const [st, setSt] = SP_REACT.useState(null);
    const load = async () => {
        setSt(await getGlasswinStatus());
    };
    SP_REACT.useEffect(() => {
        load();
    }, []);
    const onDeploy = async () => {
        setBusy(true);
        setStage("部署中...");
        try {
            const r = await glasswinDeploy();
            toaster.toast({ title: r.ok ? "部署完成" : "部署失败", body: r.message });
        }
        finally {
            setBusy(false);
            setStage("");
            await load();
        }
    };
    const onInject = async () => {
        setBusy(true);
        setStage("注入中...");
        try {
            const r = await glasswinInject();
            toaster.toast({ title: r.ok ? "注入成功" : "注入失败", body: r.message });
        }
        finally {
            setBusy(false);
            setStage("");
            await load();
        }
    };
    const onUninject = async () => {
        const r = await glasswinUninject();
        toaster.toast({ title: "提示", body: r.message });
    };
    return (SP_JSX.jsxs("div", { children: [SP_JSX.jsxs(DFL.PanelSection, { title: "\u73BB\u7483\u7A97 \u00B7 \u667A\u80FD P \u952E", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.Field, { label: "\u6E38\u620F", description: st?.game_dir || (st?.found === false ? "未找到" : "检测中...") }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.Field, { label: "Proton prefix", description: st?.prefix || "未找到 (需先运行一次游戏)" }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.Field, { label: "wine64", description: st?.wine || "未找到 Proton/wine64" }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.Field, { label: "\u90E8\u7F72\u72B6\u6001", description: st?.deployed ? "已部署" : "未部署" }) }), busy && (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs("div", { style: { display: "flex", alignItems: "center", gap: "8px" }, children: [SP_JSX.jsx(DFL.Spinner, {}), SP_JSX.jsx("span", { children: stage })] }) })), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: onDeploy, children: "1. \u90E8\u7F72\u73BB\u7483\u7A97\u6587\u4EF6" }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy || !st?.deployed, onClick: onInject, children: "2. \u6CE8\u5165\u667A\u80FD P \u952E (\u9700\u6E38\u620F\u5DF2\u542F\u52A8)" }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: onUninject, children: "\u5378\u8F7D (\u91CD\u542F\u6E38\u620F\u5373\u79FB\u9664)" }) })] }), SP_JSX.jsxs(DFL.PanelSection, { title: "\u8BF4\u660E", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx("div", { className: DFL.staticClasses.PanelSectionTitle, children: "\u73BB\u7483\u7A97\u4E3A\u300A\u8FB9\u72F1\u5DF4\u58EB\u300BWindows x64 \u63D2\u4EF6\u7BA1\u7406\u5668\uFF0C\u300C\u667A\u80FD P \u952E\u300D\u63D0\u4F9B\u81EA\u52A8\u9009\u62DB\u3001\u62FC\u70B9\u4E0E\u5B88\u5907\u3002 \u672C\u63D2\u4EF6\u901A\u8FC7 Proton \u7684 wine64 \u8C03\u7528\u5185\u7F6E\u6CE8\u5165\u5668\uFF0C\u628A SmartP.bridge.dll \u6CE8\u5165\u6E38\u620F\u8FDB\u7A0B\u3002" }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx("div", { className: DFL.staticClasses.PanelSectionTitle, children: "\u6B65\u9AA4\uFF1A\u5148\u8FD0\u884C\u4E00\u6B21\u6E38\u620F\u751F\u6210 Proton prefix \u2192 \u90E8\u7F72\u6587\u4EF6 \u2192 \u542F\u52A8\u6E38\u620F\u540E\u70B9\u6CE8\u5165\u3002" }) })] })] }));
}
function UpdateTab({ busy, setBusy, stage, setStage }) {
    const [st, setSt] = SP_REACT.useState(null);
    const load = async () => {
        setSt(await checkUpdate());
    };
    SP_REACT.useEffect(() => {
        load();
    }, []);
    const onCheck = async () => {
        setBusy(true);
        setStage("检查中...");
        try {
            await load();
            toaster.toast({ title: "检查完成", body: "已刷新版本信息" });
        }
        finally {
            setBusy(false);
            setStage("");
        }
    };
    const onUpdate = async () => {
        setBusy(true);
        setStage("下载中...");
        try {
            const r = await doUpdate();
            toaster.toast({ title: r.ok ? "更新包已下载" : "更新失败", body: r.message });
        }
        finally {
            setBusy(false);
            setStage("");
        }
    };
    return (SP_JSX.jsxs("div", { children: [SP_JSX.jsxs(DFL.PanelSection, { title: "\u63D2\u4EF6\u66F4\u65B0 (GitHub)", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.Field, { label: "\u5F53\u524D\u7248\u672C", description: st?.current || "未知" }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.Field, { label: "\u6700\u65B0\u7248\u672C", description: st?.latest || (st?.error || "检查中...") }) }), busy && (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs("div", { style: { display: "flex", alignItems: "center", gap: "8px" }, children: [SP_JSX.jsx(DFL.Spinner, {}), SP_JSX.jsx("span", { children: stage })] }) })), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: onCheck, children: "\u68C0\u67E5\u66F4\u65B0" }) }), st?.has_update && (SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: onUpdate, children: ["\u4E0B\u8F7D\u66F4\u65B0 (", st.tag, ")"] }) }))] }), SP_JSX.jsxs(DFL.PanelSection, { title: "\u8BF4\u660E", children: [SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx("div", { className: DFL.staticClasses.PanelSectionTitle, children: "\u4E0B\u8F7D\u7684 zip \u4F1A\u4FDD\u5B58\u5230\u63D2\u4EF6\u76EE\u5F55\uFF0C\u7136\u540E\u5728 Decky \u8BBE\u7F6E \u2192 Install plugin from ZIP \u9009\u62E9\u8BE5\u6587\u4EF6\u5B8C\u6210\u66F4\u65B0\u3002" }) }), SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsx("div", { className: DFL.staticClasses.PanelSectionTitle, children: "\u66F4\u65B0\u6E90\uFF1Agithub.com/jialan123/limbus-cn-decky/releases" }) })] })] }));
}
function Content() {
    const [tab, setTab] = SP_REACT.useState("hanhua");
    const [busy, setBusy] = SP_REACT.useState(false);
    const { stage, setStage } = useProgress();
    const refresh = async () => { };
    return (SP_JSX.jsxs("div", { children: [SP_JSX.jsx(DFL.PanelSection, { title: "\u529F\u80FD", children: SP_JSX.jsx(DFL.PanelSectionRow, { children: SP_JSX.jsxs("div", { style: { display: "flex", flexDirection: "column", gap: "8px" }, children: [SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: () => setTab("hanhua"), children: tab === "hanhua" ? "▶ 汉化" : "汉化" }), SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: () => setTab("glasswin"), children: tab === "glasswin" ? "▶ 玻璃窗" : "玻璃窗" }), SP_JSX.jsx(DFL.ButtonItem, { layout: "below", disabled: busy, onClick: () => setTab("update"), children: tab === "update" ? "▶ 更新" : "更新" })] }) }) }), tab === "hanhua" && (SP_JSX.jsx(HanhuaTab, { busy: busy, setBusy: setBusy, stage: stage, setStage: setStage, refresh: refresh })), tab === "glasswin" && (SP_JSX.jsx(GlasswinTab, { busy: busy, setBusy: setBusy, stage: stage, setStage: setStage })), tab === "update" && (SP_JSX.jsx(UpdateTab, { busy: busy, setBusy: setBusy, stage: stage, setStage: setStage }))] }));
}
var index = definePlugin(() => {
    console.log("Limbus CN plugin initializing");
    const progressListener = addEventListener("progress", (evt) => {
        console.log("progress:", evt);
        window.dispatchEvent(new CustomEvent("limbuscn-progress", { detail: evt }));
    });
    return {
        name: "边狱公司汉化",
        titleView: SP_JSX.jsx(SP_JSX.Fragment, { children: "\u8FB9\u72F1\u516C\u53F8\u6C49\u5316 + \u73BB\u7483\u7A97" }),
        content: SP_JSX.jsx(Content, {}),
        icon: SP_JSX.jsx(FaLanguage, {}),
        onDismount() {
            removeEventListener("progress", progressListener);
        },
    };
});

export { index as default };
//# sourceMappingURL=index.js.map
