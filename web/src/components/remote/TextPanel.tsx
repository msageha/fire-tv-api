import { Keyboard, Send } from "lucide-react";
import { useState } from "react";

import { postKeyboard } from "@/api/generated";
import { Button, Panel } from "@/components/ui";
import { useOperation } from "@/hooks/useOperation";
import { INPUT_CLASS } from "@/lib/styles";

export function TextPanel() {
  const operation = useOperation();
  const [text, setText] = useState("");

  const send = async () => {
    const sent = text;
    if (await operation.send(() => postKeyboard({ text: sent }), "文字を送りました")) {
      // 応答を待つ間に書き足した文字は、まだ送っていないので残す。
      setText((current) => (current === sent ? "" : current));
    }
  };

  return (
    <Panel
      title="文字を入力"
      icon={Keyboard}
      description="テレビで開いている入力欄 (検索欄など) に、ここで書いた文字を入れます。"
      error={operation.error}
      notice={operation.notice}
    >
      <form
        className="flex flex-wrap gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          send();
        }}
      >
        <input
          type="text"
          name="text"
          required={true}
          maxLength={1000}
          autoComplete="off"
          value={text}
          aria-label="送る文字"
          placeholder="例: となりのトトロ"
          className={`${INPUT_CLASS} flex-1 basis-48`}
          onChange={(event) => setText(event.currentTarget.value)}
        />
        <Button type="submit" variant="primary" icon={Send} disabled={operation.pending}>
          送る
        </Button>
      </form>
    </Panel>
  );
}
