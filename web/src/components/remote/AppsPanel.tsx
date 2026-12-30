import { LayoutGrid, RefreshCw } from "lucide-react";

import { type App, getApps, postAppsLaunch } from "@/api/generated";
import { Button, ErrorMessage, Panel } from "@/components/ui";
import { useOperation } from "@/hooks/useOperation";
import { useQuery } from "@/hooks/useQuery";

// 一覧を読まなくても開ける、よく使うアプリ。Prime Video は Fire TV に組み込まれていて、一覧には出ない。
const SHORTCUTS: App[] = [
  {
    app_id: "com.amazon.firetv.youtube",
    name: "YouTube",
    icon_url: "https://m.media-amazon.com/images/I/41ZKNY-jUyL.png",
  },
  {
    app_id: "com.netflix.ninja",
    name: "Netflix",
    icon_url: "https://m.media-amazon.com/images/I/416aTengF1L.png",
  },
  {
    app_id: "tv.abema",
    name: "ABEMA",
    icon_url: "https://m.media-amazon.com/images/I/719RAMj7yKL.png",
  },
  {
    app_id: "com.amazon.avod",
    name: "Prime Video",
    icon_url: "https://m.media-amazon.com/images/I/31W9hs7w0JL.png",
  },
];

export function AppsPanel() {
  const operation = useOperation();
  const apps = useQuery<App[]>();
  const others = apps.data?.filter(
    ({ app_id }) => !SHORTCUTS.some((shortcut) => shortcut.app_id === app_id),
  );
  let loadLabel = others ? "一覧を更新" : "ほかのアプリを表示";
  if (apps.pending) {
    loadLabel = "読み込み中…";
  }

  const launch = ({ app_id, name }: App) =>
    operation.send(() => postAppsLaunch({ app_id }), `「${name}」の起動を送りました`, name);

  return (
    <Panel
      title="アプリ"
      icon={LayoutGrid}
      description="テレビに入っていないアプリを選ぶと、インストールの画面が開きます。"
      error={operation.error}
      notice={operation.notice}
    >
      <ul className="grid grid-cols-2 gap-2 sm:grid-cols-4">
        {[...SHORTCUTS, ...(others ?? [])].map((app) => (
          <li key={app.app_id}>
            <Button
              shape="compact"
              className="h-full w-full"
              disabled={operation.pending}
              onClick={() => launch(app)}
            >
              {app.icon_url ? (
                <img
                  src={app.icon_url}
                  alt=""
                  loading="lazy"
                  className="aspect-video w-full rounded-lg object-contain"
                />
              ) : null}
              {/* 文節の区切りだけでは収まらない長い名前は、途中で折り返す。 */}
              <span className="w-full wrap-anywhere">{app.name}</span>
            </Button>
          </li>
        ))}
      </ul>
      {others?.length === 0 ? <p>ほかにインストール済みのアプリはありません。</p> : null}
      {/* 一覧を読むと Fire TV の操作用サービスが起動するので、画面を開いただけでは読まない。 */}
      <Button
        icon={RefreshCw}
        disabled={apps.pending}
        className="self-start"
        onClick={() => apps.run((signal) => getApps({ signal }))}
      >
        {loadLabel}
      </Button>
      <ErrorMessage message={apps.error} />
    </Panel>
  );
}
