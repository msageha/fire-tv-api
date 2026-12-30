import { useCallback, useState } from "react";

import { ApiError } from "@/api/client";
import { useFlash } from "@/hooks/useFlash";

// ページ内のすべての操作が共有する送信の列。
let queue: Promise<void> = Promise.resolve();

// 前の操作が失敗し、送らなかった操作のパネルに出す。1 つのパネルから続けて頼んだ操作を、まとめて指す。
const DROPPED_MESSAGE = "前の操作が失敗したので、続けて頼んだ操作は送っていません";

/** `dropped` は、応答を待っていた後の操作が、この失敗のために送られなかったか。 */
function failureMessage(cause: unknown, { dropped }: { dropped: boolean }): string {
  const parts = [cause instanceof Error ? cause.message : String(cause)];
  if (cause instanceof ApiError && cause.outcomeUnknown) {
    parts.push("操作が実行されたかは分からないので、状態を確かめてから操作し直してください");
  }
  if (dropped) {
    parts.push("続けて頼んだ操作は送っていません");
  }
  return parts.join("。");
}

/**
 * Fire TV を操作するリクエストを送り、失敗・送信中か・届いたことの短い知らせを持つ。状態を変えない照会には `useQuery` を使う。
 *
 * 操作は、ページ内のすべてのパネルを通して、画面で操作した順に 1 つずつ送る。「下」→「決定」→ 文字入力のように順で
 * 結果が変わるので、前の操作の応答を待ってから次を送る (API はリクエストを受け付けた順に処理するが、ブラウザは並行して
 * 送ったリクエストの到着順を保証しない)。前の操作が失敗したら、応答を待っていた後の操作は送らない (「下」が届かないまま
 * 「決定」だけが届くと、別の項目を選ぶ)。
 *
 * 失敗は、次にこのパネルから操作を送るまで出し続ける (後から届いた別の操作の成功では消さない)。
 * 成功したら `success` の文言を `notice` で知らせ、失敗したら知らせを消して、前の操作の成功と取り違えさせない。
 * 失敗の文言には操作の名前 `label` を前に付ける (同じパネルで続けて操作したときに、どの操作の失敗かを伝える)。
 * 送信中も次の操作を送れるので、2 回送ると困る操作では、呼び出し側で `pending` の間はボタンを無効にする。
 * `send` は、操作が成功したときに true を返す。
 */
export function useOperation() {
  const [error, setError] = useState<string | null>(null);
  const [inFlight, setInFlight] = useState(0);
  const [notice, flash] = useFlash();

  const send = useCallback(
    async (call: () => Promise<void>, success: string, label?: string) => {
      setError(null);
      setInFlight((count) => count + 1);
      let sent = false;
      const result = queue.then(() => {
        sent = true;
        return call();
      });
      queue = result;
      try {
        await result;
        flash(success);
        return true;
      } catch (cause) {
        // 失敗は、応答を待っていた後の操作にも順に伝わる。最後まで伝わったら、この後の操作からは送れるようにする。
        const last = queue === result;
        if (last) {
          queue = Promise.resolve();
        }
        if (sent) {
          const message = failureMessage(cause, { dropped: !last });
          setError(label === undefined ? message : `「${label}」: ${message}`);
        } else {
          // 失敗した操作が同じパネルのものなら、出ているその文言を残す。
          setError((shown) => shown ?? DROPPED_MESSAGE);
        }
        flash(null);
        return false;
      } finally {
        setInFlight((count) => count - 1);
      }
    },
    [flash],
  );

  return { error, pending: inFlight > 0, notice, send };
}
