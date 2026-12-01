import { useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { RecipeView } from '@/components/recipe-view'
import { CommentRegenerator } from '@/components/comment-regenerator'
import { ProcessingTimes } from '@/components/processing-times'
import { RecipeEditForm } from '@/components/recipe-edit-form'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { api } from '@/lib/api'
import { formatTokyo } from '@/lib/utils'
import type { RecipeData } from '@/types'

export interface SavedRecipe {
  id: number; name: string; source_url: string; created_at: string; updated_at: string
  recipe_data: RecipeData; thumbnail_data: string | null
}

export function LibraryPage() {
  const [search, setSearch] = useState('')
  const [offset, setOffset] = useState(0)
  const [selected, setSelected] = useState<SavedRecipe | null>(null)
  const [draft, setDraft] = useState<RecipeData | null>(null)
  const [busy, setBusy] = useState(false)
  const client = useQueryClient()
  const query = useQuery({ queryKey: ['library', search, offset],
    queryFn: () => api.library(search, offset), refetchInterval: 30000 })
  async function save() {
    if (!selected || !draft) return
    setBusy(true)
    try {
      setSelected(await api.updateSavedRecipe(selected.id, draft)); setDraft(null)
      await client.invalidateQueries({ queryKey: ['library'] }); toast.success('保存しました')
    } catch (e) { toast.error(String(e)) } finally { setBusy(false) }
  }
  async function remove() {
    if (!selected || !window.confirm(`「${selected.name}」を削除しますか？`)) return
    setBusy(true)
    try {
      await api.deleteSavedRecipe(selected.id); setSelected(null); setDraft(null)
      await client.invalidateQueries({ queryKey: ['library'] })
    } catch (e) { toast.error(String(e)) } finally { setBusy(false) }
  }
  if (selected) return <main className="mx-auto w-full max-w-3xl space-y-4 p-4">
    <Button variant="outline" onClick={() => { setSelected(null); setDraft(null) }}>一覧へ戻る</Button>
    <p className="text-xs text-muted-foreground">保存日時：{formatTokyo(selected.created_at)}（日本時間）</p>
    {selected.source_url && <a className="block break-all text-sm underline" href={selected.source_url} target="_blank" rel="noreferrer">元の投稿を見る</a>}
    <CommentRegenerator key={selected.id} recipe={draft ?? selected.recipe_data} onGenerated={setDraft} disabled={busy} />
    {draft ? <RecipeEditForm recipe={draft} onChange={setDraft} /> : <RecipeView recipe={selected.recipe_data} />}
    <ProcessingTimes value={selected.recipe_data.processingTimes} />
    <div className="flex flex-wrap gap-2">
      {draft ? <><Button disabled={busy} onClick={save}>保存</Button><Button disabled={busy} variant="outline" onClick={() => setDraft(null)}>キャンセル</Button></>
        : <Button onClick={() => setDraft(selected.recipe_data)}>編集</Button>}
      <Button disabled={busy} variant="destructive" onClick={remove}>削除</Button>
    </div>
  </main>
  return <main className="mx-auto w-full max-w-5xl space-y-4 p-4">
    <h1 className="text-2xl font-semibold">保存したレシピ</h1>
    <Input aria-label="レシピを検索" placeholder="料理名・材料・手順で検索" value={search} onChange={e => { setSearch(e.target.value); setOffset(0) }} />
    {query.isLoading && <p>読み込み中…</p>}
    {query.error && <p role="alert">読み込みに失敗しました：{String(query.error)}</p>}
    {query.data && <p className="text-sm text-muted-foreground">{query.data.total}件</p>}
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {query.data?.items.map(item => <button key={item.id} className="overflow-hidden rounded-xl border text-left" onClick={() => setSelected(item)}>
        {item.thumbnail_data && <img className="h-40 w-full object-cover" src={`data:image/jpeg;base64,${item.thumbnail_data}`} alt="" loading="lazy" />}
        <div className="space-y-2 p-4"><h2 className="font-semibold">{item.name}</h2><p className="text-xs text-muted-foreground">{formatTokyo(item.created_at)}</p></div>
      </button>)}
    </div>
    {query.data?.total === 0 && <p>保存されたレシピはありません。</p>}
    <div className="flex gap-2"><Button variant="outline" disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - 30))}>前へ</Button>
      <Button variant="outline" disabled={!query.data || offset + 30 >= query.data.total} onClick={() => setOffset(offset + 30)}>次へ</Button></div>
  </main>
}
