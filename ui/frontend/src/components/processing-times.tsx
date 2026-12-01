const LABELS: Record<string, string> = {
  prepare: '準備', info: '投稿情報・コメント取得', download: '動画ダウンロード',
  transcribe: '音声解析', visual: '動画内の文字抽出', image: '料理画像抽出',
  evaluate: 'レシピ生成', preview: '確認画面の準備', complete: '保存準備', upload: '保存・外部送信',
  ai_text: 'AIテキスト生成', ai_images: 'AI画像解析', ai_video_total: 'AI動画解析全体',
  video_upload: '動画アップロード', video_remote_processing: '動画の解析待ち',
  video_ai_generation: '動画からのAI生成',
  audio_analysis: '音声解析の実時間', visual_analysis: '動画内の文字解析の実時間',
  dish_image_selection: '料理写真の選択の実時間',
}

export function ProcessingTimes({ value }: { value: unknown }) {
  let data: Record<string, unknown>
  try { data = typeof value === 'string' ? JSON.parse(value) : value as Record<string, unknown> } catch { return null }
  if (!data || typeof data !== 'object') return null
  const stages = Object.entries(data).filter((item): item is [string, number] => typeof item[1] === 'number')
  const details = data.details && typeof data.details === 'object' ? Object.entries(data.details).filter((item): item is [string, number] => typeof item[1] === 'number') : []
  const slowest = [...stages].sort((a, b) => b[1] - a[1])[0]
  if (!slowest) return null
  return <details className="rounded-lg border p-3 text-sm">
    <summary className="cursor-pointer">処理時間：最も長い工程は{LABELS[slowest[0]] || slowest[0]}（{slowest[1].toFixed(1)}秒）</summary>
    <dl className="mt-3 grid grid-cols-[1fr_auto] gap-2">
      {[...stages, ...details].map(([name, seconds]) => <div key={name} className="contents"><dt>{LABELS[name] || name}</dt><dd>{seconds.toFixed(2)}秒</dd></div>)}
    </dl>
    <p className="mt-2 text-xs text-muted-foreground">音声・文字解析・写真選択は並行実行されます。内訳の時間は重なるため合算できません。キャッシュ利用時の時間も含みます。</p>
  </details>
}
