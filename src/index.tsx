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

type DownloadMode = "auto" | "direct" | "mirror";

const MODE_LABELS: Record<DownloadMode, string> = {
  auto: "自动（推荐）",
  direct: "GitHub 直连",
  mirror: "仅镜像",
};

const MODE_DESCRIPTIONS: Record<DownloadMode, string> = {
  auto: "自动测速，失败自动换源；VPN 与直连都适用",
  direct: "只使用 github.com / raw.githubusercontent.com",
  mirror: "只使用内置 GitHub 镜像，不走 GitHub 直连",
};

const NEXT_MODE: Record<DownloadMode, DownloadMode> = {
  auto: "direct",
  direct: "mirror",
  mirror: "auto",
};

// ---- 后端 callable 声明 (汉化) ----------------------------------------
const getStatus = callable<[], {
  game_dir: string;
  found: boolean;
  installed: boolean;
  version: number;
  latest_version: string;
  lang: string;
  detect_reason?: string;
}>("get_status");

const getLatest = callable<[source: DownloadMode], {
  ok: boolean;
  tag: string;
  error?: string;
}>("get_latest_version");

const locate = callable<[], { game_dir: string; found: boolean; reason?: string }>("locate");

const install = callable<[force: boolean, source: DownloadMode], {
  ok: boolean;
  message: string;
  source?: string;
  version?: string;
  attempts?: number;
}>("install");

const uninstall = callable<[], { ok: boolean; message: string }>("uninstall");

// ---- 后端 callable 声明 (插件更新) ------------------------------------
const checkUpdate = callable<[], {
  current: string;
  latest: string;
  has_update: boolean;
  tag: string;
  error?: string;
}>("check_update");

const doUpdate = callable<[source: DownloadMode], {
  ok: boolean;
  message: string;
  source?: string;
  path?: string;
}>("do_update");

type ProgressEvent = {
  stage: string;
  done: boolean;
  source?: string;
  percent?: number;
};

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

function ModeButton({ mode, setMode, busy }: {
  mode: DownloadMode;
  setMode: (m: DownloadMode) => void;
  busy: boolean;
}) {
  return (
    <PanelSection title="下载源">
      <PanelSectionRow>
        <ButtonItem
          layout="below"
          disabled={busy}
          onClick={() => setMode(NEXT_MODE[mode])}
        >
          当前：{MODE_LABELS[mode]}（点击切换）
        </ButtonItem>
      </PanelSectionRow>
      <PanelSectionRow>
        <div className={staticClasses.PanelSectionTitle}>
          {MODE_DESCRIPTIONS[mode]}
        </div>
      </PanelSectionRow>
    </PanelSection>
  );
}

function HanhuaTab({ busy, setBusy, stage, setStage, refresh, mode }: {
  busy: boolean;
  setBusy: (b: boolean) => void;
  stage: string;
  setStage: (s: string) => void;
  refresh: () => Promise<any>;
  mode: DownloadMode;
}) {
  const [status, setStatus] = useState<{
    found: boolean;
    installed: boolean;
    version: number;
    latest_version: string;
    game_dir: string;
    detect_reason?: string;
    error?: string;
  } | null>(null);

  const load = async () => {
    try {
      const s = await getStatus();
      setStatus(s);
      return s;
    } catch (e) {
      setStatus({
        found: false,
        installed: false,
        version: 0,
        latest_version: "",
        game_dir: "",
        error: e instanceof Error ? e.message : String(e),
      });
      return null;
    }
  };

  useEffect(() => {
    load();
  }, []);

  // 最新版本单独查询，网络慢/失败都不影响游戏目录显示。
  useEffect(() => {
    if (!status?.found || !status?.game_dir) return;
    let alive = true;
    getLatest(mode)
      .then((r) => {
        if (alive && r.ok && r.tag) {
          setStatus((prev) =>
            prev ? { ...prev, latest_version: r.tag } : prev
          );
        }
      })
      .catch(() => {});
    return () => {
      alive = false;
    };
  }, [mode, status?.found, status?.game_dir]);

  const onInstall = async (force: boolean) => {
    setBusy(true);
    setStage("准备中...");
    try {
      const r = await install(force, mode);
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
            description={
              status?.error
                ? `检测失败: ${status.error}`
                : status?.game_dir ||
                  (status?.found === false
                    ? status?.detect_reason
                      ? `未找到（${status.detect_reason}）`
                      : "未找到"
                    : "检测中...")
            }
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
                try {
                  const r = await locate();
                  toaster.toast({
                    title: r.found ? "已找到游戏" : "仍未找到",
                    body:
                      r.game_dir ||
                      r.reason ||
                      "请确认已通过 Steam 安装 Limbus Company",
                  });
                } catch (e) {
                  toaster.toast({
                    title: "检测异常",
                    body: e instanceof Error ? e.message : String(e),
                  });
                }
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

function UpdateTab({ busy, setBusy, stage, setStage, mode }: {
  busy: boolean;
  setBusy: (b: boolean) => void;
  stage: string;
  setStage: (s: string) => void;
  mode: DownloadMode;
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
      const r = await doUpdate(mode);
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
  const [tab, setTab] = useState<"hanhua" | "update">("hanhua");
  const [mode, setMode] = useState<DownloadMode>("auto");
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
              onClick={() => setTab("update")}
            >
              {tab === "update" ? "▶ 更新" : "更新"}
            </ButtonItem>
          </div>
        </PanelSectionRow>
      </PanelSection>

      <ModeButton mode={mode} setMode={setMode} busy={busy} />

      {tab === "hanhua" && (
        <HanhuaTab
          busy={busy}
          setBusy={setBusy}
          stage={stage}
          setStage={setStage}
          refresh={refresh}
          mode={mode}
        />
      )}
      {tab === "update" && (
        <UpdateTab busy={busy} setBusy={setBusy} stage={stage} setStage={setStage} mode={mode} />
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
    titleView: <>边狱公司汉化</>,
    content: <Content />,
    icon: <FaLanguage />,
    onDismount() {
      removeEventListener("progress", progressListener);
    },
  };
});
