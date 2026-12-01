import { useCallback, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import {
  BrainIcon,
  LanguagesIcon,
  SendIcon,
  MicIcon,
  VideoIcon,
  ListIcon,
  DatabaseBackupIcon,
  SaveIcon,
  UploadIcon,
  Trash2Icon,
  DownloadIcon,
  UsersIcon,
  UtensilsIcon,
} from 'lucide-react'

import { api } from '@/lib/api'
import type { AiProvider, AppConfig } from '@/types'
import { useSession } from '@/hooks/use-session'
import { AccountCard } from '@/components/settings/account-card'
import { NotificationsCard } from '@/components/settings/notifications-card'
import { UsersCard } from '@/components/settings/users-card'
import { AiProvidersCard } from '@/components/settings/ai-providers-card'

import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Label } from '@/components/ui/label'
import { Input } from '@/components/ui/input'
import { Button } from '@/components/ui/button'
import { Switch } from '@/components/ui/switch'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
  AlertDialogTrigger,
} from '@/components/ui/alert-dialog'

type Draft = Partial<AppConfig>

// The dialects that expose an OpenAI-compatible /audio/transcriptions endpoint.
const AUDIO_API_TYPES = ['openai', 'openai-compatible']

/** Picks one of the configured providers by id, showing its name. */
function ProviderPicker({
  providers,
  value,
  onChange,
  emptyLabel = 'No provider configured',
}: {
  providers: AiProvider[]
  value: string
  onChange: (value: string) => void
  emptyLabel?: string
}) {
  const named = providers.filter(p => p.name.trim())
  if (named.length === 0) {
    return <p className="text-sm text-muted-foreground">{emptyLabel}</p>
  }
  // A provider that was renamed or removed leaves the saved id pointing
  // nowhere; falling back to the first keeps the select from rendering blank.
  const current = named.some(p => p.id === value) ? value : named[0].id
  return (
    <Select value={current} onValueChange={onChange}>
      <SelectTrigger className="w-full">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {named.map(provider => (
          <SelectItem key={provider.id} value={provider.id}>
            {provider.name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  )
}

function useDraft(loaded: AppConfig | undefined) {
  const [draft, setDraft] = useState<Draft>({})

  function get<K extends keyof AppConfig>(key: K): AppConfig[K] {
    if (key in draft) return draft[key] as AppConfig[K]
    return (loaded?.[key] ?? '') as AppConfig[K]
  }

  function set<K extends keyof AppConfig>(key: K, value: AppConfig[K]) {
    setDraft(prev => ({ ...prev, [key]: value }))
  }

  function reset() {
    setDraft({})
  }

  const dirty = Object.keys(draft).length > 0

  return { get, set, reset, draft, dirty }
}

function FieldHint({ children }: { children: React.ReactNode }) {
  return <p className="text-xs text-muted-foreground mt-1">{children}</p>
}

function Field({ label, hint, children }: { label: string; hint?: React.ReactNode; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <Label>{label}</Label>
      {children}
      {hint && <FieldHint>{hint}</FieldHint>}
    </div>
  )
}

export function SettingsPage() {
  const queryClient = useQueryClient()
  const { data: session, isLoading: sessionLoading } = useSession()
  const isAdmin = session?.is_admin ?? false
  const localAuth = session?.local_auth_enabled ?? false

  const { data: loaded, isLoading: configLoading } = useQuery({
    queryKey: ['config'],
    queryFn: () => api.getConfig(),
    // Instance configuration holds the API keys, so the server refuses it to
    // non-admins. Not asking avoids a pointless 403 on every visit.
    enabled: isAdmin,
  })

  const { get, set, reset, draft, dirty } = useDraft(loaded)

  const [providers, setProvidersState] = useState<AiProvider[] | null>(null)

  const setProviders = useCallback(
    (next: AiProvider[]) => {
      // Adopting the server's registry on first render is not an edit, so
      // only a later change marks the form dirty and gets saved.
      if (providers !== null) set('ai_providers', JSON.stringify(next))
      setProvidersState(next)
    },
    [providers, set],
  )

  const [saving, setSaving] = useState(false)
  const [cookiesUploading, setCookiesUploading] = useState(false)
  const cookiesFileRef = useRef<HTMLInputElement>(null)
  const importFileRef = useRef<HTMLInputElement>(null)

  async function handleSave() {
    if (!dirty) return
    setSaving(true)
    try {
      await api.saveConfig(draft)
      toast.success('Settings saved')
      if (providers) {
        queryClient.setQueryData(
          ['aiProviders'],
          (current: { providers: AiProvider[] } | undefined) =>
            current ? { ...current, providers } : current,
        )
      }
      reset()
      await queryClient.invalidateQueries({ queryKey: ['config'] })
      await queryClient.invalidateQueries({ queryKey: ['aiProviders'] })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to save settings')
    } finally {
      setSaving(false)
    }
  }

  async function handleCookiesUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file) return
    e.target.value = ''
    setCookiesUploading(true)
    try {
      const result = await api.uploadCookies(file)
      toast.success(result.message)
      await queryClient.invalidateQueries({ queryKey: ['config'] })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to upload cookies file')
    } finally {
      setCookiesUploading(false)
    }
  }

  async function handleDeleteCookies() {
    try {
      const result = await api.deleteCookies()
      toast.success(result.message)
      await queryClient.invalidateQueries({ queryKey: ['config'] })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to delete cookies')
    }
  }

  async function handleExport() {
    try {
      const data = await api.exportSettings()
      const blob = new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      const date = new Date().toISOString().slice(0, 10).replace(/-/g, '')
      a.href = url
      a.download = `settings-${date}.json`
      document.body.appendChild(a)
      a.click()
      document.body.removeChild(a)
      URL.revokeObjectURL(url)
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to export settings')
    }
  }

  async function handleImport(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0]
    if (!file) return
    e.target.value = ''
    try {
      const text = await file.text()
      const parsed: unknown = JSON.parse(text)
      await api.importSettings(parsed)
      toast.success('Settings imported successfully')
      reset()
      await queryClient.invalidateQueries({ queryKey: ['config'] })
    } catch (err) {
      toast.error(err instanceof Error ? err.message : 'Failed to import settings')
    }
  }

  // null until the providers card has adopted the server's (already migrated)
  // registry, so an unedited page never saves a list it has not seen.
  const providerRows = providers ?? []
  const extractionProvider =
    get('ai_extraction_provider') || get('llm_provider') || providerRows[0]?.id || ''
  const transcriptionMode = get('transcription_mode') || 'local'
  const mealieEnabled = get('mealie_enabled') === 'true'
  const tandoorEnabled = get('tandoor_enabled') === 'true'
  const confirmBeforeUpload = get('confirm_before_upload') === 'true'
  // Default on: the lookup needs no key, so only an explicit 'false' means off.
  const nutritionLookupEnabled = get('nutrition_lookup_enabled') !== 'false'
  const hasCookiesFile = Boolean(loaded?.yt_dlp_cookies_file)

  if (sessionLoading || (isAdmin && configLoading)) {
    return (
      <div className="p-6 text-muted-foreground text-sm">設定を読み込み中…</div>
    )
  }

  // Non-admins get their own account and nothing else: everything below is
  // instance-wide, and the server refuses it to them anyway.
  if (!isAdmin) {
    return (
      <div className="mx-auto max-w-2xl px-4 py-6 flex flex-col gap-6">
        <div>
          <h1 className="text-xl font-semibold">設定</h1>
          <p className="text-sm text-muted-foreground mt-1">
            解析の設定は管理者が変更できます。
          </p>
        </div>
        <NotificationsCard />
        {localAuth && session && <AccountCard username={session.user} />}
      </div>
    )
  }

  return (
    <div className="mx-auto max-w-2xl px-4 py-6 pb-24 flex flex-col gap-6">
      <div>
        <h1 className="text-xl font-semibold">設定</h1>
        <p className="text-sm text-muted-foreground mt-1">Pick-a-Recipeの設定を変更します</p>
      </div>

      <AiProvidersCard providers={providers} onChange={setProviders} />

      {/* AI Extraction */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <BrainIcon className="size-4" />
            AI解析
          </CardTitle>
          <CardDescription>
            Which of the providers above turns raw video and page content into a
            structured recipe. It also reads on-screen text and picks the dish photo,
            so it needs a model that can see images.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <Field label="プロバイダー">
            <ProviderPicker
              providers={providerRows}
              value={extractionProvider}
              onChange={v => set('ai_extraction_provider', v)}
            />
          </Field>
        </CardContent>
      </Card>

      {/* Nutrition */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <UtensilsIcon className="size-4" />
            栄養情報の参照
          </CardTitle>
          <CardDescription>
            Ingredients are costed from a built-in table first. Anything it does not
            recognise can be looked up live in Open Food Facts.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <div className="flex items-center gap-3">
            <Switch
              id="nutrition_lookup_enabled"
              checked={nutritionLookupEnabled}
              onCheckedChange={checked =>
                set('nutrition_lookup_enabled', checked ? 'true' : 'false')
              }
            />
            <div>
              <Label htmlFor="nutrition_lookup_enabled">
                不明な材料をOpen Food Factsで検索
              </Label>
              <p className="text-xs text-muted-foreground">
                An{' '}
                <a
                  href="https://world.openfoodfacts.org/"
                  target="_blank"
                  rel="noreferrer"
                  className="underline underline-offset-2 hover:text-foreground"
                >
                  公開食品データベース
                </a>{' '}
                with worldwide coverage. No API key or account needed. Turn this
                off for a fully offline instance; the built-in table keeps
                working either way.
              </p>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Recipe Language */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <LanguagesIcon className="size-4" />
            レシピの言語
          </CardTitle>
        </CardHeader>
        <CardContent className="grid grid-cols-1 sm:grid-cols-2 gap-4">
          <Field
            label="レシピの言語"
            hint="レシピの出力言語を指定します。"
          >
            <Input
              type="text"
              placeholder="Japanese"
              value={get('recipe_lang')}
              onChange={e => set('recipe_lang', e.target.value)}
            />
          </Field>
          <Field
            label="音声解析の言語コード"
            hint={
              <>
                言語コードを指定（例：日本語はja、英語はen。 <code className="font-mono text-xs">he</code>, <code className="font-mono text-xs">en</code>).
              </>
            }
          >
            <Input
              type="text"
              placeholder="ja"
              value={get('target_language')}
              onChange={e => set('target_language', e.target.value)}
            />
          </Field>
        </CardContent>
      </Card>

      {/* Recipe Export */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <SendIcon className="size-4" />
            外部サービス連携（任意）
          </CardTitle>
          <CardDescription>
            レシピはこのアプリに保存します。既存の外部連携設定は移行確認のため保持しています。
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            {/* Mealie */}
            <Card className={mealieEnabled ? '' : 'opacity-60'}>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle className="text-sm">Mealie</CardTitle>
                  <Switch
                    checked={mealieEnabled}
                    onCheckedChange={checked =>
                      set('mealie_enabled', checked ? 'true' : 'false')
                    }
                    aria-label="Mealie連携を有効化"
                  />
                </div>
                <CardDescription className="text-xs">
                  {mealieEnabled ? '有効' : '無効'}
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-3">
                <Field label="Mealie URL">
                  <Input
                    type="url"
                    placeholder="http://localhost:9925"
                    autoComplete="off"
                    value={get('mealie_host')}
                    onChange={e => set('mealie_host', e.target.value)}
                  />
                </Field>
                <Field label="MealieのAPIキー">
                  <Input
                    type="password"
                    placeholder="MealieのAPIキー"
                    autoComplete="off"
                    value={get('mealie_api_key')}
                    onChange={e => set('mealie_api_key', e.target.value)}
                  />
                </Field>
              </CardContent>
            </Card>

            {/* Tandoor */}
            <Card className={tandoorEnabled ? '' : 'opacity-60'}>
              <CardHeader>
                <div className="flex items-center justify-between">
                  <CardTitle className="text-sm">Tandoor</CardTitle>
                  <Switch
                    checked={tandoorEnabled}
                    onCheckedChange={checked =>
                      set('tandoor_enabled', checked ? 'true' : 'false')
                    }
                    aria-label="Tandoor連携を有効化"
                  />
                </div>
                <CardDescription className="text-xs">
                  {tandoorEnabled ? '有効' : '無効'}
                </CardDescription>
              </CardHeader>
              <CardContent className="flex flex-col gap-3">
                <Field label="Tandoor URL">
                  <Input
                    type="url"
                    placeholder="https://tandoor.example.com"
                    autoComplete="off"
                    value={get('tandoor_host')}
                    onChange={e => set('tandoor_host', e.target.value)}
                  />
                </Field>
                <Field label="TandoorのAPIキー">
                  <Input
                    type="password"
                    placeholder="TandoorのAPIキー"
                    autoComplete="off"
                    value={get('tandoor_api_key')}
                    onChange={e => set('tandoor_api_key', e.target.value)}
                  />
                </Field>
              </CardContent>
            </Card>
          </div>

          {!mealieEnabled && !tandoorEnabled && (
            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-sm text-amber-700 dark:text-amber-400">
              <strong>外部サービス連携は無効です。</strong> 単体モードではMealie・Tandoorを有効にする必要はありません。
            </div>
          )}

          <div className="flex items-center gap-3">
            <Switch
              id="confirm_before_upload"
              checked={confirmBeforeUpload}
              onCheckedChange={checked =>
                set('confirm_before_upload', checked ? 'true' : 'false')
              }
            />
            <div>
              <Label htmlFor="confirm_before_upload">外部送信前に確認する（旧連携モード）</Label>
              <FieldHint>単体モードでは情報不足のときだけ確認待ちになります。</FieldHint>
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Speech to text */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <MicIcon className="size-4" />
            音声の文字起こし
          </CardTitle>
          <CardDescription>
            Turning the video&apos;s audio into text. Whisper runs on this server and
            needs no API; a provider transcribes over the network instead, which is
            faster on a small machine. Off skips audio entirely, so Whisper is never
            loaded. Use it when the only configured provider cannot transcribe and
            the local model is too heavy for this machine.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <Field label="音声解析の方法">
            <Select
              value={transcriptionMode}
              onValueChange={v => set('transcription_mode', v)}
            >
              <SelectTrigger className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="off">無効（動画内の文字のみ）</SelectItem>
                <SelectItem value="local">サーバー上のWhisper（API不要）</SelectItem>
                <SelectItem value="provider">設定済みのAIプロバイダー</SelectItem>
              </SelectContent>
            </Select>
          </Field>

          {transcriptionMode === 'off' ? (
            <p className="text-xs text-muted-foreground">
              Audio is ignored. Recipes are built from on-screen text and the
              description, and Whisper is not loaded.
            </p>
          ) : transcriptionMode === 'local' ? (
            <>
              <Field
                label="Whisperのモデル"
                hint="大きいモデルほど高精度ですが時間がかかります。通常はSmallを推奨します。"
              >
                <Select
                  value={get('whisper_model') || 'small'}
                  onValueChange={v => set('whisper_model', v)}
                >
                  <SelectTrigger className="w-full">
                    <SelectValue />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="tiny">Tiny（最速・精度低め）</SelectItem>
                    <SelectItem value="base">Base</SelectItem>
                    <SelectItem value="small">Small（推奨）</SelectItem>
                    <SelectItem value="medium">Medium</SelectItem>
                    <SelectItem value="large-v3">Large v3（高精度・低速）</SelectItem>
                  </SelectContent>
                </Select>
              </Field>

              <Field
                label="HuggingFace token"
                hint={
                  <>
                    Optional, and not an AI provider key: it only downloads the Whisper
                    weights faster and at a higher rate limit. Get one at{' '}
                    <a
                      href="https://huggingface.co/settings/tokens"
                      target="_blank"
                      rel="noreferrer"
                      className="underline underline-offset-2 hover:text-foreground"
                    >
                      huggingface.co/settings/tokens
                    </a>
                  </>
                }
              >
                <Input
                  type="password"
                  placeholder="hf_..."
                  value={get('hf_token')}
                  onChange={e => set('hf_token', e.target.value)}
                />
              </Field>
            </>
          ) : (
            <>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <Field
                  label="プロバイダー"
                  hint="音声解析にはOpenAI互換の音声APIが必要です。"
                >
                  <ProviderPicker
                    providers={providerRows.filter(p => AUDIO_API_TYPES.includes(p.api_type))}
                    value={get('transcription_provider')}
                    onChange={v => set('transcription_provider', v)}
                    emptyLabel="音声API対応のプロバイダーがありません"
                  />
                </Field>
                <Field
                  label="モデル"
                  hint="例：whisper-1、gpt-4o-transcribe、whisper-large-v3"
                >
                  <Input
                    type="text"
                    placeholder="whisper-1"
                    autoComplete="off"
                    autoCapitalize="none"
                    spellCheck={false}
                    value={get('transcription_model')}
                    onChange={e => set('transcription_model', e.target.value)}
                  />
                </Field>
              </div>
              <p className="text-xs text-muted-foreground">
                If the provider fails, the job falls back to Whisper on this server
                rather than losing the audio.
              </p>
            </>
          )}
        </CardContent>
      </Card>

      {/* Video Downloads */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <VideoIcon className="size-4" />
            動画の取得（Instagram・YouTubeなど）
          </CardTitle>
          <CardDescription>
            動画を取得できない場合はCookieを設定してください。Instagramなどではログインが必要な場合があります。
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <Field
            label="ブラウザーからCookieを取得"
            hint="サーバー上のブラウザーからCookieを取得します。Docker環境ではCookieファイルをアップロードしてください。"
          >
            <Select
              value={get('yt_dlp_cookies_browser') || ''}
              onValueChange={v => set('yt_dlp_cookies_browser', v)}
            >
              <SelectTrigger className="w-full">
                <SelectValue placeholder="使用しない" />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="">使用しない</SelectItem>
                <SelectItem value="chrome">Chrome</SelectItem>
                <SelectItem value="firefox">Firefox</SelectItem>
                <SelectItem value="safari">Safari</SelectItem>
                <SelectItem value="edge">Edge</SelectItem>
                <SelectItem value="opera">Opera</SelectItem>
                <SelectItem value="brave">Brave</SelectItem>
                <SelectItem value="vivaldi">Vivaldi</SelectItem>
                <SelectItem value="chromium">Chromium</SelectItem>
              </SelectContent>
            </Select>
          </Field>

          <div className="flex flex-col gap-1.5">
            <Label>Cookieファイルをアップロード</Label>
            <div className="flex items-center gap-3 flex-wrap">
              <Button
                variant="outline"
                size="sm"
                disabled={cookiesUploading}
                onClick={() => cookiesFileRef.current?.click()}
              >
                <UploadIcon />
                {cookiesUploading ? 'アップロード中…' : 'cookies.txtを選択'}
              </Button>
              {hasCookiesFile && (
                <AlertDialog>
                  <AlertDialogTrigger asChild>
                    <Button variant="destructive" size="sm">
                      <Trash2Icon />
                      Cookieを削除
                    </Button>
                  </AlertDialogTrigger>
                  <AlertDialogContent>
                    <AlertDialogHeader>
                      <AlertDialogTitle>Cookieファイルを削除しますか？</AlertDialogTitle>
                      <AlertDialogDescription>
                        Cookieファイルを削除すると、ログインが必要な動画を取得できなくなる場合があります。
                      </AlertDialogDescription>
                    </AlertDialogHeader>
                    <AlertDialogFooter>
                      <AlertDialogCancel>キャンセル</AlertDialogCancel>
                      <AlertDialogAction variant="destructive" onClick={handleDeleteCookies}>
                        削除
                      </AlertDialogAction>
                    </AlertDialogFooter>
                  </AlertDialogContent>
                </AlertDialog>
              )}
              <span className="text-sm text-muted-foreground">
                {hasCookiesFile ? 'Cookieファイル設定済み' : 'Cookieファイル未設定'}
              </span>
            </div>
            <input
              ref={cookiesFileRef}
              type="file"
              accept=".txt"
              className="hidden"
              onChange={handleCookiesUpload}
            />
            <FieldHint>
              Upload a Netscape-format cookies.txt file exported from your browser.{' '}
              <a
                href="https://github.com/yt-dlp/yt-dlp/wiki/FAQ#how-do-i-pass-cookies-to-yt-dlp"
                target="_blank"
                rel="noreferrer"
                className="underline underline-offset-2 hover:text-foreground"
              >
                Cookieのエクスポート方法
              </a>
            </FieldHint>
          </div>

          <div className="rounded-lg border border-border bg-muted/40 px-3 py-2 text-sm text-muted-foreground">
            <p className="font-medium text-foreground mb-1">Cookieを取得する手順：</p>
            <ol className="list-decimal list-inside space-y-0.5">
              <li>「Get cookies.txt LOCALLY」などのブラウザー拡張機能を追加します。</li>
              <li>ブラウザーでInstagramなどにログインします。</li>
              <li>拡張機能で対象サイトのCookieを書き出します。</li>
              <li>書き出したcookies.txtを上のボタンからアップロードします。</li>
            </ol>
          </div>
        </CardContent>
      </Card>

      {/* Queue */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <ListIcon className="size-4" />
            処理待ち
          </CardTitle>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <Field
            label="同時に処理する件数"
            hint="環境変数MAX_CONCURRENT_JOBSで上書きできます。"
          >
            <Input
              type="number"
              min={1}
              max={16}
              value={get('max_concurrent_jobs') || '3'}
              onChange={e => {
                const clamped = Math.min(16, Math.max(1, Number(e.target.value)))
                set('max_concurrent_jobs', String(clamped))
              }}
              className="w-28"
            />
          </Field>
        </CardContent>
      </Card>

      <NotificationsCard />

      {localAuth && session && (
        <>
          <AccountCard username={session.user} />
          <UsersCard currentUsername={session.user} />
        </>
      )}

      {!localAuth && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <UsersIcon className="size-4" />
              アカウント
            </CardTitle>
            <CardDescription>
              Sign-in, accounts and admin rights come from your identity
              provider. Add or remove people there, and use its groups to
              decide who administers this instance.
            </CardDescription>
          </CardHeader>
        </Card>
      )}

      {/* Backup */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <DatabaseBackupIcon className="size-4" />
            設定のバックアップ
          </CardTitle>
          <CardDescription>
            設定をJSONファイルで保存・復元できます。
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <div className="flex flex-wrap gap-4">
            <div className="flex flex-col gap-1.5">
              <Button variant="outline" onClick={handleExport}>
                <DownloadIcon />
                エクスポート
              </Button>
              <FieldHint>APIキーを含む設定を端末へ保存します。</FieldHint>
            </div>
            <div className="flex flex-col gap-1.5">
              <Button variant="outline" onClick={() => importFileRef.current?.click()}>
                <UploadIcon />
                インポート
              </Button>
              <FieldHint>以前保存した設定ファイルから復元します。</FieldHint>
              <input
                ref={importFileRef}
                type="file"
                accept=".json"
                className="hidden"
                onChange={handleImport}
              />
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Sticky save bar */}
      {dirty && (
        <div className="fixed bottom-0 left-0 right-0 z-40 flex justify-end border-t border-border bg-background/90 px-4 py-3 backdrop-blur-sm">
          <Button onClick={handleSave} disabled={saving}>
            <SaveIcon />
            {saving ? '保存中…' : 'Save Settings'}
          </Button>
        </div>
      )}
    </div>
  )
}
