import { isKeyOf } from "@/lib/records";

// API は、前の操作を待つ時間も含めて 25 秒で操作を打ち切る (api/src/firetv/remote.py)。その応答を受け取れるよう、それより長く待つ。
const TIMEOUT_MS = 30_000;

const HTTP_NO_CONTENT = 204;
const HTTP_CONFLICT = 409;
const HTTP_UNPROCESSABLE_CONTENT = 422;
const HTTP_BAD_GATEWAY = 502;
const HTTP_GATEWAY_TIMEOUT = 504;

interface ValidationIssue {
  loc: (string | number)[];
  msg: string;
}

function isValidationIssue(value: unknown): value is ValidationIssue {
  return typeof value === "object" && value !== null && "loc" in value && "msg" in value;
}

/** API の失敗は `{"detail": <文字列>}`、入力の検証の失敗 (422) は `{"detail": [{loc, msg, ...}]}` で返る。 */
function detailOf(error: unknown): string | null {
  if (typeof error !== "object" || error === null || !("detail" in error)) {
    return null;
  }
  const { detail } = error;
  if (typeof detail === "string") {
    return detail;
  }
  if (Array.isArray(detail)) {
    return detail
      .filter(isValidationIssue)
      .map(({ loc, msg }) => `${loc.filter((part) => part !== "body").join(".")}: ${msg}`)
      .join(" / ");
  }
  return null;
}

/** 409 の応答が `code` に持つ、操作できない理由 (api/src/api/schemas.py の Conflict) ごとの文言。 */
const CONFLICT_MESSAGES = {
  not_paired: "Fire TV がこの画面からの操作を受け付けません。「ペアリング」でやり直してください",
  pin_rejected: "PIN が違います。PIN を出し直して、新しい番号を入れてください",
  keyboard_closed: "テレビで入力欄が開いていません。検索欄などを選んでから送ってください",
};

function conflictMessageOf(error: unknown): string | null {
  if (typeof error !== "object" || error === null || !("code" in error)) {
    return null;
  }
  const { code } = error;
  return typeof code === "string" && isKeyOf(CONFLICT_MESSAGES, code)
    ? CONFLICT_MESSAGES[code]
    : null;
}

function messageOf(status: number, { detail, body }: { detail: string; body: unknown }): string {
  switch (status) {
    case HTTP_CONFLICT:
      return conflictMessageOf(body) ?? detail;
    case HTTP_UNPROCESSABLE_CONTENT:
      return `入力の値を確かめてください (${detail})`;
    case HTTP_BAD_GATEWAY:
      return `Fire TV とのやり取りでエラーになりました (${detail})`;
    case HTTP_GATEWAY_TIMEOUT:
      return `Fire TV が応答しません。電源とネットワークを確かめてください (${detail})`;
    default:
      return detail;
  }
}

/** 失敗の応答と、本文が無いか JSON でない成功の応答を、画面に出せる文言の失敗にする。 */
function errorOf(response: Response, { body, cause }: { body: unknown; cause: unknown }): ApiError {
  const detail = response.ok ? null : detailOf(body);
  if (detail === null) {
    // API の失敗は detail を持つ。持たない応答 (API との間の proxy が返す 502 など) は API の応答ではないので、
    // status から Fire TV の失敗と判断せず、応答が無いときと同じく扱う。
    return new ApiError(`API サーバーから想定外の応答が返りました (HTTP ${response.status})`, {
      cause,
    });
  }
  return new ApiError(messageOf(response.status, { detail, body }), {
    outcomeUnknown: response.status === HTTP_GATEWAY_TIMEOUT,
  });
}

/**
 * 画面に出せる文言の、API の呼び出しの失敗。`outcomeUnknown` は、頼んだ操作が実行されたか分からないとき true になる
 * (API から応答が無いときと、API が Fire TV との通信の途中で打ち切ったとき)。
 */
export class ApiError extends Error {
  readonly outcomeUnknown: boolean;

  constructor(
    message: string,
    { outcomeUnknown = true, cause }: { outcomeUnknown?: boolean; cause?: unknown } = {},
  ) {
    super(message, { cause });
    this.name = "ApiError";
    this.outcomeUnknown = outcomeUnknown;
  }
}

/**
 * orval が生成する API の関数 (`generated.ts`) が要求を送る fetch。成功の応答の本文 (204 では undefined) を返し、失敗は画面に出せる文言の
 * `ApiError` にする。呼び出し側の中止と時間切れの両方で打ち切る。AbortSignal.any は Safari 17.4 より前に無いので、
 * 手で合成する。時間切れかは、fetch が投げる例外の種類ではなくタイマーが打ち切ったかで決める (本文を読む途中の中止を
 * AbortError で返すブラウザがある)。
 */
export async function fetcher<T>(url: string, init: RequestInit): Promise<T> {
  const controller = new AbortController();
  const { signal } = init;
  if (signal?.aborted === true) {
    controller.abort(signal.reason);
  }
  // 照会は同じ signal を画面を離れるまで使い回すので、終わった要求の listener は外す。
  const listening = new AbortController();
  signal?.addEventListener("abort", () => controller.abort(signal.reason), {
    once: true,
    signal: listening.signal,
  });
  let timedOut = false;
  const timer = setTimeout(() => {
    // 呼び出し側が先に中止していたら、その中止として扱う。
    timedOut = !controller.signal.aborted;
    controller.abort();
  }, TIMEOUT_MS);
  let response: Response;
  let text: string;
  try {
    response = await fetch(url, { ...init, signal: controller.signal });
    text = await response.text();
  } catch (cause) {
    throw new ApiError(
      timedOut
        ? "API サーバーが時間内に応答しませんでした"
        : "API サーバーと通信できませんでした。サーバーが起動しているか確かめてください",
      { cause },
    );
  } finally {
    clearTimeout(timer);
    listening.abort();
  }
  let body: unknown;
  let parseError: SyntaxError | undefined;
  try {
    body = text === "" ? undefined : JSON.parse(text);
  } catch (cause) {
    if (!(cause instanceof SyntaxError)) {
      throw cause;
    }
    parseError = cause;
  }
  if (!response.ok || (body === undefined && response.status !== HTTP_NO_CONTENT)) {
    throw errorOf(response, { body, cause: parseError });
  }
  // biome-ignore lint/nursery/noUnsafeTypeAssertion: この画面を配る API サーバー自身の応答なので、本文の形は検証せず、API の OpenAPI から生成した呼び出し側の型 (T) とみなす。
  return body as T;
}
