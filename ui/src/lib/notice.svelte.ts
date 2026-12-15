/** The one status line above every screen: confirmations and errors. */

export type NoticeKind = "ok" | "error";

export const notice = $state<{ text: string; kind: NoticeKind }>({ text: "", kind: "ok" });

export function say(text: string, kind: NoticeKind = "ok"): void {
  notice.text = text;
  notice.kind = kind;
}
