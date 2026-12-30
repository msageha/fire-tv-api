import { useCallback, useEffect } from "react";

import { type DeviceDescription, getDevice, getPairing, type Pairing } from "@/api/generated";
import { AppsPanel } from "@/components/remote/AppsPanel";
import { DevicePanel } from "@/components/remote/DevicePanel";
import { KeyPanel } from "@/components/remote/KeyPanel";
import { LinkPanel } from "@/components/remote/LinkPanel";
import { PairingPanel } from "@/components/remote/PairingPanel";
import { TextPanel } from "@/components/remote/TextPanel";
import { Disclosure } from "@/components/ui";
import { useQuery } from "@/hooks/useQuery";

/** 開いたときに読むのは、テレビの画面にもスリープにも影響しない、Fire TV の接続先・名前・機種とペアリングの有無だけにする。 */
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
      <DevicePanel
        device={device.data}
        paired={pairing.data?.paired === true}
        error={pairing.error ?? device.error}
      />
      {pairing.data?.paired === false ? <PairingPanel onPaired={reloadPairing} /> : null}
      {pairing.data?.paired === true ? (
        <>
          {/* 広い画面では 2 列にする。CSS の order で並べ替えると、Tab で移る順と見た目の順がずれるので、要素の順そのものを決める。 */}
          <div className="grid grid-cols-1 items-start gap-4 lg:grid-cols-2">
            <KeyPanel />
            <div className="flex flex-col gap-4">
              <AppsPanel />
              <LinkPanel />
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
