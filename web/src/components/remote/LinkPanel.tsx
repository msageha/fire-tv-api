import { ExternalLink, Link } from "lucide-react";
import { useState } from "react";

import { postLinksOpen } from "@/api/generated";
import { Button, Panel } from "@/components/ui";
import { useOperation } from "@/hooks/useOperation";
import { INPUT_CLASS } from "@/lib/styles";

export function LinkPanel() {
  const operation = useOperation();
  const [url, setUrl] = useState("");

  const open = async () => {
    const sent = url;
    if (await operation.send(() => postLinksOpen({ url: sent }), "リンクを送りました")) {
      // 応答を待つ間に書き換えた URL は、まだ送っていないので残す。
      setUrl((current) => (current === sent ? "" : current));
    }
  };

  return (
    <Panel
      title="リンクを開く"
      icon={Link}
      description="YouTube の動画か Netflix の作品の URL を、テレビのアプリで開きます。"
      error={operation.error}
      notice={operation.notice}
    >
      <form
        className="flex flex-wrap gap-2"
        onSubmit={(event) => {
          event.preventDefault();
          open();
        }}
      >
        <input
          type="url"
          name="url"
          required={true}
          maxLength={2000}
          autoComplete="off"
          value={url}
          aria-label="開く URL"
          placeholder="https://youtu.be/…"
          className={`${INPUT_CLASS} flex-1 basis-48`}
          onChange={(event) => setUrl(event.currentTarget.value)}
        />
        <Button type="submit" variant="primary" icon={ExternalLink} disabled={operation.pending}>
          開く
        </Button>
      </form>
    </Panel>
  );
}
