import { ChevronDown, CircleCheck, CircleExclamationPoint, type LucideIcon } from "lucide-react";
import type { ButtonHTMLAttributes, ReactNode } from "react";

const VARIANT_CLASS = {
  default:
    "bg-neutral-100 text-neutral-900 hover:bg-neutral-200 dark:bg-neutral-800 dark:text-neutral-100 dark:hover:bg-neutral-700",
  // 背景の上に浮いて見えるボタン (リモコンの十字キーなど)。
  raised:
    "bg-white text-neutral-900 shadow ring-1 ring-neutral-200 hover:bg-neutral-50 dark:bg-neutral-700 dark:text-neutral-100 dark:ring-neutral-600 dark:hover:bg-neutral-600",
  primary: "bg-blue-600 text-white hover:bg-blue-700",
} as const;

// 形と大きさ。呼び出し側の className で余白や大きさを上書きすると、Tailwind では同じプロパティのどちらが効くかが
// class の順で決まらないので、ここで選ばせる。circle は大きさ (size-*) を className で渡す。
const SHAPE_CLASS = {
  default: "min-h-12 gap-2 rounded-xl px-4 whitespace-nowrap",
  // 決まった幅の列に並べるボタン。アイコンを上・文字を下に積み、文字に幅を全部使わせる。
  // 文字を大きくしたときは、はみ出さずにボタンの中で (文節の区切りで) 折り返す。
  compact: "min-h-16 flex-col gap-1 rounded-xl px-1 py-2 text-center leading-tight",
  circle: "rounded-full",
} as const;

/**
 * 1 つの機能をまとめたカード。失敗 (`error`) は本文の下に、成功の短い知らせ (`notice`) は見出しの下の行に出す。
 * `notice` を渡さないカードには、知らせの行を置かない。
 */
export function Panel({
  title,
  icon: Icon,
  description,
  error,
  notice,
  children,
}: {
  title: string;
  icon?: LucideIcon | undefined;
  description?: string;
  error?: string | null;
  notice?: string | null;
  children: ReactNode;
}) {
  return (
    <section className="flex flex-col gap-4 rounded-2xl bg-white p-4 shadow-sm sm:p-5 ring-1 ring-neutral-200 dark:bg-neutral-900 dark:ring-neutral-800">
      <header className="flex flex-col gap-1">
        <h2 className="flex items-center gap-2 font-bold text-lg">
          {Icon ? <Icon aria-hidden={true} className="size-5 text-neutral-500" /> : null}
          {title}
        </h2>
        {/* 知らせの行は、空 (null) でも 1 行分の高さを取っておき、出たり消えたりしても下のボタンを動かさない。 */}
        {notice === undefined ? null : (
          <p
            role="status"
            className="flex min-h-7 items-start gap-1 text-emerald-700 dark:text-emerald-400"
          >
            {notice ? (
              <>
                <CircleCheck aria-hidden={true} className="mt-1 size-5 shrink-0" />
                {notice}
              </>
            ) : null}
          </p>
        )}
      </header>
      {description ? (
        <p className="-mt-2 text-neutral-600 dark:text-neutral-400">{description}</p>
      ) : null}
      {children}
      <ErrorMessage message={error} />
    </section>
  );
}

export function ErrorMessage({ message }: { message: string | null | undefined }) {
  return message ? (
    <p
      role="alert"
      className="flex items-start gap-2 rounded-lg bg-red-50 p-3 text-red-800 dark:bg-red-950 dark:text-red-200"
    >
      <CircleExclamationPoint aria-hidden={true} className="mt-0.5 size-5 shrink-0" />
      {message}
    </p>
  ) : null;
}

export function Button({
  variant = "default",
  shape = "default",
  icon: Icon,
  className = "",
  type = "button",
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: keyof typeof VARIANT_CLASS;
  shape?: keyof typeof SHAPE_CLASS;
  icon?: LucideIcon | undefined;
}) {
  return (
    <button
      type={type}
      className={`inline-flex items-center justify-center font-medium transition-transform focus-visible:outline-3 focus-visible:outline-blue-500 focus-visible:outline-offset-2 active:scale-95 disabled:cursor-not-allowed disabled:opacity-40 disabled:active:scale-100 ${SHAPE_CLASS[shape]} ${VARIANT_CLASS[variant]} ${className}`}
      {...props}
    >
      {Icon ? <Icon aria-hidden={true} className="size-5 shrink-0" /> : null}
      {children}
    </button>
  );
}

/** 入力欄と、その上に置く見出し。 */
export function Field({
  label,
  className = "",
  children,
}: {
  label: string;
  className?: string;
  children: ReactNode;
}) {
  return (
    // biome-ignore lint/a11y/noLabelWithoutControl: 入力欄は children として label の中に入る。biome は children の中身を見ない。
    <label className={`flex flex-col gap-1 ${className}`}>
      <span className="font-medium">{label}</span>
      {children}
    </label>
  );
}

/** 押すと開く欄。めったに使わない項目を畳んでおく。 */
export function Disclosure({ label, children }: { label: string; children: ReactNode }) {
  return (
    <details className="group">
      <summary className="flex min-h-12 cursor-pointer list-none items-center gap-2 rounded-xl px-2 font-medium text-neutral-700 hover:bg-neutral-100 dark:text-neutral-300 dark:hover:bg-neutral-800 [&::-webkit-details-marker]:hidden">
        <ChevronDown
          aria-hidden={true}
          className="size-5 shrink-0 transition-transform group-open:rotate-180"
        />
        {label}
      </summary>
      <div className="mt-2">{children}</div>
    </details>
  );
}
