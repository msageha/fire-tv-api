import { useCallback, useEffect } from "react";

import { type DeviceDescription, getDevice, getPairing, type Pairing } from "@/api/generated";
import { AppsPanel } from "@/components/remote/AppsPanel";
import { KeyPanel } from "@/components/remote/KeyPanel";
import { PairingPanel } from "@/components/remote/PairingPanel";
import { TextPanel } from "@/components/remote/TextPanel";
import { Disclosure, ErrorMessage } from "@/components/ui";
import { useQuery } from "@/hooks/useQuery";

/** 開いたときに読むのは、テレビの画面にもスリープにも影響しない、Fire TV の名前とペアリングの有無だけにする。 */
export function RemotePage() {
  const device = useQuery<DeviceDescription>();
  const pairing = useQuery<Pairing>();
  const { run: runDevice } = device;
  const { run: runPairing } = pairing;
  const reloadPairing = useCallback(
    () => runPairing((signal) => getPairing({ signal })),
    [runPairing],
  );

  useEffect(() => {
    runDevice((signal) => getDevice({ signal }));
    reloadPairing();
  }, [runDevice, reloadPairing]);

  return (
    <div className="flex flex-col gap-4">
      <ErrorMessage message={pairing.error ?? device.error} />
      <p className="min-h-7 text-neutral-600 dark:text-neutral-400">{device.data?.friendly_name}</p>
      {pairing.data?.paired === false ? <PairingPanel onPaired={reloadPairing} /> : null}
      {pairing.data?.paired === true ? (
        <>
          {/* 広い画面では 2 列にする。CSS の order で並べ替えると、Tab で移る順と見た目の順がずれるので、要素の順そのものを決める。 */}
          <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
            <KeyPanel />
            <div className="flex flex-col gap-4">
              <AppsPanel />
              <TextPanel />
            </div>
          </div>
          <Disclosure label="ペアリングをやり直す">
            <PairingPanel onPaired={reloadPairing} />
          </Disclosure>
        </>
      ) : null}
    </div>
  );
}
