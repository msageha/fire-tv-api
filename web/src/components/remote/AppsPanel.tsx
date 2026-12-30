import { LayoutGrid, RefreshCw } from "lucide-react";

import { type App, getApps, postAppsLaunch } from "@/api/generated";
import { Button, Panel } from "@/components/ui";
import { useOperation } from "@/hooks/useOperation";
import { useQuery } from "@/hooks/useQuery";

export function AppsPanel() {
  const operation = useOperation();
  const apps = useQuery<App[]>();

  const launch = ({ app_id, name }: App) =>
    operation.send(() => postAppsLaunch({ app_id }), `「${name}」を開きました`, name);

  return (
    <Panel
      title="アプリ"
      icon={LayoutGrid}
      error={operation.error ?? apps.error}
      notice={operation.notice}
    >
      {apps.data === undefined ? null : (
        <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3">
          {apps.data.map((app) => (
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
                {app.name}
              </Button>
            </li>
          ))}
        </ul>
      )}
      {apps.data?.length === 0 ? <p>インストール済みのアプリがありません。</p> : null}
      {/* 一覧を読むと Fire TV の操作用サービスが起動するので、画面を開いただけでは読まない。 */}
      <Button
        icon={RefreshCw}
        disabled={apps.pending}
        className="self-start"
        onClick={() => apps.run((signal) => getApps({ signal }))}
      >
        {apps.data === undefined ? "一覧を表示" : "一覧を更新"}
      </Button>
    </Panel>
  );
}
