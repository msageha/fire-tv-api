import { Info, Tv } from "lucide-react";

import { type DeviceDescription, getStatus, type SystemStatus } from "@/api/generated";
import { Button, Disclosure, ErrorMessage, Panel } from "@/components/ui";
import { useQuery } from "@/hooks/useQuery";
import { isKeyOf } from "@/lib/records";

// 識別子だけでは、どの製品か分からない。AFTSS は 2 つの製品が使う。
const MODEL_NAMES = {
  AFTSSS: "Fire TV Stick (第 3 世代)",
  AFTSS: "Fire TV Stick Lite / HD",
};

function Details({ items }: { items: [term: string, value: string][] }) {
  return (
    <dl className="flex flex-col gap-2">
      {items.map(([term, value]) => (
        <div key={term} className="sm:grid sm:grid-cols-[11rem_1fr] sm:gap-4">
          <dt className="text-neutral-600 dark:text-neutral-400">{term}</dt>
          <dd className="break-all">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** 読むと Fire TV の操作用サービスが起動するので、頼まれたときだけ読む。 */
function SystemDetails() {
  const { data, error, pending, run } = useQuery<SystemStatus>();
  if (data) {
    return (
      <Details
        items={[
          ["OS のビルド", data.os_version],
          ["OS の系統", data.platform_type],
          ["操作用サービスの版", data.service_version],
        ]}
      />
    );
  }
  return (
    <>
      <Button
        icon={Info}
        disabled={pending}
        className="self-start"
        onClick={() => run((signal) => getStatus({ signal }))}
      >
        {pending ? "読み込み中…" : "OS の情報を表示"}
      </Button>
      <ErrorMessage message={error} />
    </>
  );
}

/** 操作する相手がどの Fire TV かを示す。 */
export function DevicePanel({
  device,
  paired,
  error,
}: {
  device: DeviceDescription | undefined;
  paired: boolean;
  error: string | null;
}) {
  if (device === undefined) {
    return (
      <Panel title="接続先の Fire TV" icon={Tv} error={error}>
        {error === null ? <p className="min-h-28">読み込み中…</p> : null}
      </Panel>
    );
  }
  const { friendly_name, host, model_name, udn } = device;
  const product = isKeyOf(MODEL_NAMES, model_name) ? MODEL_NAMES[model_name] : model_name;
  return (
    <Panel title="接続先の Fire TV" icon={Tv} error={error}>
      <div>
        <p className="font-bold text-xl">{friendly_name}</p>
        <p className="text-neutral-600 dark:text-neutral-400">{`${product} · ${host}`}</p>
      </div>
      <Disclosure label="詳しい情報">
        <div className="flex flex-col gap-2">
          <Details
            items={[
              ["機種の識別子", model_name],
              ["機体の ID (UDN)", udn],
            ]}
          />
          {paired ? <SystemDetails /> : null}
        </div>
      </Disclosure>
    </Panel>
  );
}
