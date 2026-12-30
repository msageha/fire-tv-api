import { Link2, Tv } from "lucide-react";
import { useState } from "react";

import { postPairingStart, postPairingVerify } from "@/api/generated";
import { Button, Field, Panel } from "@/components/ui";
import { useOperation } from "@/hooks/useOperation";
import { INPUT_CLASS } from "@/lib/styles";

/** `onPaired` は、ペアリングが済んだ後に呼ぶ。 */
export function PairingPanel({ onPaired }: { onPaired: () => void }) {
  const operation = useOperation();
  const [pinShown, setPinShown] = useState(false);
  const [pin, setPin] = useState("");

  const showPin = async () => {
    setPin("");
    setPinShown(await operation.send(() => postPairingStart(), "テレビに PIN を出しました"));
  };

  const verify = async () => {
    if (await operation.send(() => postPairingVerify({ pin }), "ペアリングできました")) {
      setPinShown(false);
      onPaired();
    }
  };

  return (
    <Panel
      title="ペアリング"
      icon={Link2}
      description="テレビに 4 桁の PIN を出し、その番号をここに入れると、この画面から操作できるようになります。"
      error={operation.error}
      notice={operation.notice}
    >
      <Button
        variant={pinShown ? "default" : "primary"}
        icon={Tv}
        disabled={operation.pending}
        className="self-start"
        onClick={showPin}
      >
        {pinShown ? "PIN を出し直す" : "テレビに PIN を出す"}
      </Button>
      {pinShown ? (
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault();
            verify();
          }}
        >
          <Field label="テレビに出た PIN" className="w-40">
            <input
              type="text"
              name="pin"
              inputMode="numeric"
              autoComplete="off"
              required={true}
              pattern="[0-9]{4}"
              maxLength={4}
              title="4 桁の数字"
              value={pin}
              className={INPUT_CLASS}
              onChange={(event) => setPin(event.currentTarget.value)}
            />
          </Field>
          <Button type="submit" variant="primary" disabled={operation.pending}>
            ペアリングする
          </Button>
        </form>
      ) : null}
    </Panel>
  );
}
