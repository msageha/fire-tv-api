import {
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ChevronUp,
  FastForward,
  Gamepad2,
  House,
  type LucideIcon,
  Menu,
  Play,
  Rewind,
  Undo2,
} from "lucide-react";

import { postKey, type RemoteKey } from "@/api/generated";
import { Button, Disclosure, Panel } from "@/components/ui";
import { useOperation } from "@/hooks/useOperation";
import { entriesOf } from "@/lib/records";

/** dpad は十字キー、main はいつも見せるボタン、more は「そのほかのボタン」に畳むボタン。 */
type KeyGroup = "dpad" | "main" | "more";

const KEYS: Record<RemoteKey, { label: string; group: KeyGroup; icon?: LucideIcon }> = {
  up: { label: "上", group: "dpad", icon: ChevronUp },
  left: { label: "左", group: "dpad", icon: ChevronLeft },
  select: { label: "決定", group: "dpad" },
  right: { label: "右", group: "dpad", icon: ChevronRight },
  down: { label: "下", group: "dpad", icon: ChevronDown },
  back: { label: "戻る", group: "main", icon: Undo2 },
  home: { label: "ホーム", group: "main", icon: House },
  menu: { label: "メニュー", group: "main", icon: Menu },
  rewind: { label: "早戻し", group: "main", icon: Rewind },
  play_pause: { label: "再生・一時停止", group: "main", icon: Play },
  fast_forward: { label: "早送り", group: "main", icon: FastForward },
  volume_down: { label: "音量を下げる", group: "more" },
  volume_up: { label: "音量を上げる", group: "more" },
  mute: { label: "消音", group: "more" },
  power: { label: "テレビの電源", group: "more" },
  sleep: { label: "スリープ", group: "more" },
  wakeup: { label: "スリープから復帰", group: "more" },
};

// 十字キーは、丸い台の上に十字に並べる。
const DPAD_POSITION: Partial<Record<RemoteKey, string>> = {
  up: "col-start-2 row-start-1",
  left: "col-start-1 row-start-2",
  select: "col-start-2 row-start-2",
  right: "col-start-3 row-start-2",
  down: "col-start-2 row-start-3",
};

export function KeyPanel() {
  // キーは続けて押せるようにし、送信中も無効にしない (2 回押すのは 2 回操作したいとき)。
  const operation = useOperation();
  const keys = entriesOf(KEYS);
  const inGroup = (group: KeyGroup) => keys.filter(([, key]) => key.group === group);

  const press = (button: RemoteKey) => {
    const { label } = KEYS[button];
    operation.send(() => postKey({ button }), `「${label}」を送りました`, label);
  };

  return (
    <Panel title="リモコン" icon={Gamepad2} error={operation.error} notice={operation.notice}>
      {/* 台は画面の幅に合わせて縮み、ボタンは格子の区画に対する割合で大きさを決める (文字を大きくしてもはみ出さない)。 */}
      <div className="mx-auto grid aspect-square w-full max-w-64 grid-cols-3 grid-rows-3 place-items-center rounded-full bg-neutral-100 p-3 dark:bg-neutral-800">
        {inGroup("dpad").map(([button, { label, icon }]) =>
          icon ? (
            <Button
              key={button}
              variant="raised"
              shape="circle"
              icon={icon}
              aria-label={label}
              title={label}
              className={`size-[85%] [&_svg]:size-8 ${DPAD_POSITION[button] ?? ""}`}
              onClick={() => press(button)}
            />
          ) : (
            <Button
              key={button}
              variant="primary"
              shape="circle"
              className={`size-full text-lg ${DPAD_POSITION[button] ?? ""}`}
              onClick={() => press(button)}
            >
              {label}
            </Button>
          ),
        )}
      </div>
      <div className="grid grid-cols-3 gap-2">
        {inGroup("main").map(([button, { label, icon }]) => (
          <Button key={button} icon={icon} shape="compact" onClick={() => press(button)}>
            {label}
          </Button>
        ))}
      </div>
      <Disclosure label="そのほかのボタン">
        <div className="grid grid-cols-2 gap-2">
          {inGroup("more").map(([button, { label }]) => (
            <Button key={button} shape="compact" onClick={() => press(button)}>
              {label}
            </Button>
          ))}
        </div>
      </Disclosure>
    </Panel>
  );
}
