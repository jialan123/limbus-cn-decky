import {
  ButtonItem,
  PanelSection,
  PanelSectionRow,
  Field,
  Spinner,
  staticClasses,
} from "@decky/ui";
import {
  addEventListener,
  removeEventListener,
  callable,
  definePlugin,
  toaster,
} from "@decky/api";
import { useEffect, useState } from "react";
import { FaLanguage } from "react-icons/fa";

// ---- 后端 callable 声明 (汉化) ----------------------------------------
const getStatus = callable<[], {
  game_dir: string;
  found: boolean;
  installed: boolean;
  version: number;
  latest_version: string;
  lang: string;
}>("get_status");

const locate = callable<[], { game_dir: string; found: boolean }>("locate");

const install = callable<[force: boolean], { ok: boolean; message: string }>("install");

const uninstall = callable<[], { ok: boolean; message: string }>("uninstall");

// ---- 后端 callable 声明 (玻璃窗 / 更新) --------------------------------
const getGlasswinStatus = callable<[], {
  game_dir: string;
  found: boolean;
  wine: string;
  prefix: string;
  target: string;
  deployed: boolean;
  bridge_exists: boolean;
}>("get_glasswin_status");

const glasswinDeploy = callable<[], { ok: boolean; message: string; target?: string }>(
  "glasswin_deploy"
);

const glasswinInject = callable<[], { ok: boolean; message: string; detail?: string }>(
  "glasswin_inject"
);

const glasswinUninject = callable<[], { ok: boolean; message: string }>(
  "glasswin_uninject"
);

const checkUpdate = callable<[], {
  current: string;
  latest: string;
  has_update: boolean;
  tag: string;
  error?: string;
}>("check_update");

const doUpdate = callable<[], { ok: boolean; message: string }>("do_update");

type ProgressEvent = { stage: string; done: boolean };

function useProgress() {
  const [stage, setStage] = useState("");
  useEffect(() => {
    const onProgress = (e: Event) => {
      const detail = (e as CustomEvent<ProgressEvent>).detail;
      if (detail) setStage(detail.stage);
    };
    window.addEventListener("limbuscn-progress", onProgress);
    return () => window.removeEventListener("limbuscn-progress", onProgress);
  }, []);
  return { stage, setStage };
}

function HanhuaTab({ busy, setBusy, stage, setStage, refresh }: {
  busy: boolean;
  setBusy: (b: boolean) => void;
  stage: string;
  setStage: (s: string) => void;
  refresh: () => Promise<any>;
}) {
  const [status, setStatus] = useState<{
    found: boolean;
    installed: boolean;
    version: number;
    latest_version: string;
    game_dir: string;
  } | null>(null);

  const load = async () => {
    const s = await getStatus();
    setStatus(s);
    return s;
  };

  useEffect(() => {
    load();
  }, []);

  const onInstall = async (force: boolean) => {
    setBusy(true);
    setStage("准备中...");
    try {
      const r = await install(force);
      toaster.toast({ title: r.ok ? "汉化安装完成" : "安装失败", body: r.message });
    } finally {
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
    } finally {
      setBusy(false);
      setStage("");
      await load();
      await refresh();
    }
  };

  const installed = status?.installed ?? false;
  const upToDate =
    installed &&
    !!status?.version &&
    !!status?.latest_version &&
    Number(status.latest_version) === status.version;

  return (
    <div>
      <PanelSection title="零协会汉化 (边狱公司)">
        <PanelSectionRow>
          <Field
            label="游戏目录"
            description={status?.game_dir || (status?.found === false ? "未找到" : "检测中...")}
          />
        </PanelSectionRow>

        <PanelSectionRow>
          <Field
            label="安装状态"
            description={installed ? `已安装, 本地版本 ${status?.version}` : "未安装"}
          />
        </PanelSectionRow>

        {installed && (
          <PanelSectionRow>
            <Field label="最新版本" description={status?.latest_version || "未知"} />
          </PanelSectionRow>
        )}

        {busy && (
          <PanelSectionRow>
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              <Spinner />
              <span>{stage}</span>
            </div>
          </PanelSectionRow>
        )}

        <PanelSectionRow>
          <ButtonItem
            layout="below"
            disabled={busy || !status?.found}
            onClick={() => onInstall(false)}
          >
            {installed ? (upToDate ? "已是最新版本" : "更新汉化") : "安装汉化"}
          </ButtonItem>
        </PanelSectionRow>

        {installed && (
          <PanelSectionRow>
            <ButtonItem layout="below" disabled={busy} onClick={() => onInstall(true)}>
              强制重装
            </ButtonItem>
          </PanelSectionRow>
        )}

        {installed && (
          <PanelSectionRow>
            <ButtonItem layout="below" disabled={busy} onClick={onUninstall}>
              卸载汉化
            </ButtonItem>
          </PanelSectionRow>
        )}

        {!status?.found && (
          <PanelSectionRow>
            <ButtonItem
              layout="below"
              disabled={busy}
              onClick={async () => {
                const r = await locate();
                toaster.toast({
                  title: r.found ? "已找到游戏" : "仍未找到",
                  body: r.game_dir || "请确认已通过 Steam 安装 Limbus Company",
                });
                await load();
              }}
            >
              重新检测游戏
            </ButtonItem>
          </PanelSectionRow>
        )}
      </PanelSection>

      <PanelSection title="使用说明">
        <PanelSectionRow>
          <div className={staticClasses.PanelSectionTitle}>
            安装完成后, 进入游戏, 在登录页左下角点击语言按钮, 选择 LLC_zh-CN 即可启用汉化。
          </div>
        </PanelSectionRow>
        <PanelSectionRow>
          <div className={staticClasses.PanelSectionTitle}>
            汉化资源由零协会 (LocalizeLimbusCompany) 提供, 本插件仅负责下载与安装。
          </div>
        </PanelSectionRow>
      </PanelSection>
    </div>
  );
}

function GlasswinTab({ busy, setBusy, stage, setStage }: {
  busy: boolean;
  setBusy: (b: boolean) => void;
  stage: string;
  setStage: (s: string) => void;
}) {
  const [st, setSt] = useState<{
    game_dir: string;
    found: boolean;
    wine: string;
    prefix: string;
    target: string;
    deployed: boolean;
    bridge_exists: boolean;
  } | null>(null);

  const load = async () => {
    setSt(await getGlasswinStatus());
  };

  useEffect(() => {
    load();
  }, []);

  const onDeploy = async () => {
    setBusy(true);
    setStage("部署中...");
    try {
      const r = await glasswinDeploy();
      toaster.toast({ title: r.ok ? "部署完成" : "部署失败", body: r.message });
    } finally {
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
    } finally {
      setBusy(false);
      setStage("");
      await load();
    }
  };

  const onUninject = async () => {
    const r = await glasswinUninject();
    toaster.toast({ title: "提示", body: r.message });
  };

  return (
    <div>
      <PanelSection title="玻璃窗 · 智能 P 键">
        <PanelSectionRow>
          <Field
            label="游戏"
            description={st?.game_dir || (st?.found === false ? "未找到" : "检测中...")}
          />
        </PanelSectionRow>
        <PanelSectionRow>
          <Field label="Proton prefix" description={st?.prefix || "未找到 (需先运行一次游戏)"} />
        </PanelSectionRow>
        <PanelSectionRow>
          <Field label="wine64" description={st?.wine || "未找到 Proton/wine64"} />
        </PanelSectionRow>
        <PanelSectionRow>
          <Field
            label="部署状态"
            description={st?.deployed ? "已部署" : "未部署"}
          />
        </PanelSectionRow>

        {busy && (
          <PanelSectionRow>
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              <Spinner />
              <span>{stage}</span>
            </div>
          </PanelSectionRow>
        )}

        <PanelSectionRow>
          <ButtonItem layout="below" disabled={busy} onClick={onDeploy}>
            1. 部署玻璃窗文件
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={busy || !st?.deployed} onClick={onInject}>
            2. 注入智能 P 键 (需游戏已启动)
          </ButtonItem>
        </PanelSectionRow>
        <PanelSectionRow>
          <ButtonItem layout="below" disabled={busy} onClick={onUninject}>
            卸载 (重启游戏即移除)
          </ButtonItem>
        </PanelSectionRow>
      </PanelSection>

      <PanelSection title="说明">
        <PanelSectionRow>
          <div className={staticClasses.PanelSectionTitle}>
            玻璃窗为《边狱巴士》Windows x64 插件管理器，「智能 P 键」提供自动选招、拼点与守备。
            本插件通过 Proton 的 wine64 调用内置注入器，把 SmartP.bridge.dll 注入游戏进程。
          </div>
        </PanelSectionRow>
        <PanelSectionRow>
          <div className={staticClasses.PanelSectionTitle}>
            步骤：先运行一次游戏生成 Proton prefix → 部署文件 → 启动游戏后点注入。
          </div>
        </PanelSectionRow>
      </PanelSection>
    </div>
  );
}

function UpdateTab({ busy, setBusy, stage, setStage }: {
  busy: boolean;
  setBusy: (b: boolean) => void;
  stage: string;
  setStage: (s: string) => void;
}) {
  const [st, setSt] = useState<{
    current: string;
    latest: string;
    has_update: boolean;
    tag: string;
    error?: string;
  } | null>(null);

  const load = async () => {
    setSt(await checkUpdate());
  };

  useEffect(() => {
    load();
  }, []);

  const onCheck = async () => {
    setBusy(true);
    setStage("检查中...");
    try {
      await load();
      toaster.toast({ title: "检查完成", body: "已刷新版本信息" });
    } finally {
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
    } finally {
      setBusy(false);
      setStage("");
    }
  };

  return (
    <div>
      <PanelSection title="插件更新 (GitHub)">
        <PanelSectionRow>
          <Field label="当前版本" description={st?.current || "未知"} />
        </PanelSectionRow>
        <PanelSectionRow>
          <Field label="最新版本" description={st?.latest || (st?.error || "检查中...")} />
        </PanelSectionRow>

        {busy && (
          <PanelSectionRow>
            <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
              <Spinner />
              <span>{stage}</span>
            </div>
          </PanelSectionRow>
        )}

        <PanelSectionRow>
          <ButtonItem layout="below" disabled={busy} onClick={onCheck}>
            检查更新
          </ButtonItem>
        </PanelSectionRow>
        {st?.has_update && (
          <PanelSectionRow>
            <ButtonItem layout="below" disabled={busy} onClick={onUpdate}>
              下载更新 ({st.tag})
            </ButtonItem>
          </PanelSectionRow>
        )}
      </PanelSection>

      <PanelSection title="说明">
        <PanelSectionRow>
          <div className={staticClasses.PanelSectionTitle}>
            下载的 zip 会保存到插件目录，然后在 Decky 设置 → Install plugin from ZIP 选择该文件完成更新。
          </div>
        </PanelSectionRow>
        <PanelSectionRow>
          <div className={staticClasses.PanelSectionTitle}>
            更新源：github.com/jialan123/limbus-cn-decky/releases
          </div>
        </PanelSectionRow>
      </PanelSection>
    </div>
  );
}

function Content() {
  const [tab, setTab] = useState<"hanhua" | "glasswin" | "update">("hanhua");
  const [busy, setBusy] = useState(false);
  const { stage, setStage } = useProgress();

  const refresh = async () => {};

  return (
    <div>
      <PanelSection title="功能">
        <PanelSectionRow>
          <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
            <ButtonItem
              layout="below"
              disabled={busy}
              onClick={() => setTab("hanhua")}
            >
              {tab === "hanhua" ? "▶ 汉化" : "汉化"}
            </ButtonItem>
            <ButtonItem
              layout="below"
              disabled={busy}
              onClick={() => setTab("glasswin")}
            >
              {tab === "glasswin" ? "▶ 玻璃窗" : "玻璃窗"}
            </ButtonItem>
            <ButtonItem
              layout="below"
              disabled={busy}
              onClick={() => setTab("update")}
            >
              {tab === "update" ? "▶ 更新" : "更新"}
            </ButtonItem>
          </div>
        </PanelSectionRow>
      </PanelSection>

      {tab === "hanhua" && (
        <HanhuaTab busy={busy} setBusy={setBusy} stage={stage} setStage={setStage} refresh={refresh} />
      )}
      {tab === "glasswin" && (
        <GlasswinTab busy={busy} setBusy={setBusy} stage={stage} setStage={setStage} />
      )}
      {tab === "update" && (
        <UpdateTab busy={busy} setBusy={setBusy} stage={stage} setStage={setStage} />
      )}
    </div>
  );
}

export default definePlugin(() => {
  console.log("Limbus CN plugin initializing");

  const progressListener = addEventListener<[ProgressEvent]>("progress", (evt) => {
    console.log("progress:", evt);
    window.dispatchEvent(new CustomEvent("limbuscn-progress", { detail: evt }));
  });

  return {
    name: "边狱公司汉化",
    titleView: <>边狱公司汉化 + 玻璃窗</>,
    content: <Content />,
    icon: <FaLanguage />,
    onDismount() {
      removeEventListener("progress", progressListener);
    },
  };
});
