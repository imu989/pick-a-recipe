import { useEffect, useId, useRef, useState } from 'react'
import { Button } from '@/components/ui/button'
import { Label } from '@/components/ui/label'
import { Textarea } from '@/components/ui/textarea'
import { api } from '@/lib/api'
import { recipeChanges } from '@/lib/recipe-changes'
import type { RecipeData } from '@/types'

export function CommentRegenerator({ recipe, onGenerated, disabled }: {
  recipe: RecipeData
  onGenerated: (recipe: RecipeData) => void
  disabled?: boolean
}) {
  const id = useId()
  const [comment, setComment] = useState('')
  const [pending, setPending] = useState(false)
  const [message, setMessage] = useState('')
  const [changes, setChanges] = useState<ReturnType<typeof recipeChanges> | null>(null)
  const request = useRef<AbortController | null>(null)

  useEffect(() => () => request.current?.abort(), [])

  async function generate() {
    if (!comment.trim() || request.current || disabled) return
    const controller = new AbortController()
    request.current = controller
    setPending(true)
    setMessage('')
    setChanges(null)
    try {
      const result = await api.regenerateFromComment(recipe, comment.trim(), controller.signal)
      if (!controller.signal.aborted) {
        const changes = recipeChanges(recipe, result.recipe)
        onGenerated(result.recipe)
        setChanges(changes)
        setMessage('再生成しました。下の内容を確認して保存してください。')
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        setMessage(error instanceof Error ? error.message : '再生成できませんでした。')
      }
    } finally {
      request.current = null
      if (!controller.signal.aborted) setPending(false)
    }
  }

  return (
    <div className="space-y-2 rounded-lg border p-3">
      <Label htmlFor={id}>投稿者コメントから再生成</Label>
      <Textarea id={id} rows={4} maxLength={20000} value={comment}
        placeholder="材料・分量・作り方が書かれたコメントを貼り付け"
        disabled={pending || disabled} onChange={(event) => setComment(event.target.value)} />
      <Button type="button" size="sm" variant="outline" disabled={pending || disabled || !comment.trim()}
        onClick={() => void generate()}>
        {pending ? '再生成中…' : 'コメントから再生成'}
      </Button>
      {message && <p role="status" className="text-sm">{message}</p>}
      {changes && (
        <section aria-labelledby={`${id}-changes`} className="space-y-2 rounded-md border bg-muted/40 p-3 text-sm">
          <h3 id={`${id}-changes`} className="font-semibold">再生成による変更</h3>
          {changes.length === 0 && <p>変更はありません。</p>}
          {changes.map(({ label, added, removed, reordered }) => (
            <div key={label}>
              <h4 className="font-medium">{label}</h4>
              {reordered && <p>手順の順番が変わりました。</p>}
              <ul className="space-y-1">
                {removed.map((line, index) => (
                  <li key={`removed-${index}`} className="flex min-w-0 gap-2">
                    <span className="shrink-0 font-medium text-destructive">削除</span>
                    <span className="min-w-0 break-words">{line}</span>
                  </li>
                ))}
                {added.map((line, index) => (
                  <li key={`added-${index}`} className="flex min-w-0 gap-2">
                    <span className="shrink-0 font-medium text-primary">追加</span>
                    <span className="min-w-0 break-words">{line}</span>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </section>
      )}
    </div>
  )
}
