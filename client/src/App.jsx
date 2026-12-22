import { useCallback, useEffect, useRef, useState } from 'react'
import './App.css'

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')
const CHAT_ENDPOINT = `${API_BASE_URL}/api/chat`
const VOICE_ENDPOINT = `${API_BASE_URL}/api/voice`
const CONVERSATIONS_ENDPOINT = `${API_BASE_URL}/api/conversations`
const HEALTH_ENDPOINT = `${API_BASE_URL}/health`
const BRANCH_LOGIN_ENDPOINT = `${API_BASE_URL}/api/login`
const BRANCH_PROFILE_STORAGE_KEY = 'aster-branch-profile'
const MODEL_USAGE_STORAGE_KEY = 'edupilot-model-usage-v1'
const MODEL_USAGE_TOTALS_STORAGE_KEY = 'edupilot-model-usage-totals-v1'
const MODEL_SELECTION_STORAGE_KEY = 'edupilot-model-selection-v1'
const VOICE_PIPELINE = 'separate'


const prompts = [
  {
    icon: 'book',
    title: 'Add a new student',
    description: 'Learn the student registration workflow',
    query: 'How do I add a new student?',
  },
  {
    icon: 'route',
    title: 'Manage school transport',
    description: 'Explore routes, vehicles, and assignments',
    query: 'How do I manage student transport?',
  },
  {
    icon: 'calendar',
    title: 'Understand attendance',
    description: 'Get help with attendance workflows',
    query: 'How does student attendance tracking work?',
  },
  {
    icon: 'sparkles',
    title: 'Ask a general question',
    description: 'Get a clear answer from your AI assistant',
    query: 'What are some practical ways to improve parent engagement?',
  },
]

const EMPTY_MESSAGES = []

function getStoredBranchId() {
  return getStoredBranchProfile()?.branch_id ?? null
}

function getStoredBranchProfile() {
  const storedProfile = sessionStorage.getItem(BRANCH_PROFILE_STORAGE_KEY)
  if (!storedProfile) return null

  try {
    const profile = JSON.parse(storedProfile)
    if (
      profile
      && typeof profile === 'object'
      && !Array.isArray(profile)
      && Number.isSafeInteger(profile.branch_id)
      && typeof profile.branch_name === 'string'
    ) {
      return profile
    }

    console.error('[auth] Stored branch profile has an invalid shape.')
    return null
  } catch (error) {
    if (!(error instanceof SyntaxError)) throw error
    console.error('[auth] Stored branch profile is not valid JSON.', error)
    return null
  }
}

function Icon({ name, size = 18, className = '' }) {
  const sharedProps = {
    'aria-hidden': true,
    className,
    fill: 'none',
    height: size,
    stroke: 'currentColor',
    strokeLinecap: 'round',
    strokeLinejoin: 'round',
    strokeWidth: 1.8,
    viewBox: '0 0 24 24',
    width: size,
  }

  const paths = {
    arrow: <><path d="M12 19V5" /><path d="m6 11 6-6 6 6" /></>,
    book: <><path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v17H6.5A2.5 2.5 0 0 1 4 17.5z" /><path d="M4 17.5A2.5 2.5 0 0 1 6.5 15H20" /><path d="M8 7h8M8 10h6" /></>,
    calendar: <><rect height="17" rx="2.5" width="18" x="3" y="4" /><path d="M16 2v4M8 2v4M3 10h18" /><path d="m9 15 2 2 4-4" /></>,
    check: <><path d="m5 12 4 4L19 6" /></>,
    close: <><path d="m18 6-12 12M6 6l12 12" /></>,
    microphone: <><rect height="12" rx="6" width="8" x="8" y="2" /><path d="M5 10v2a7 7 0 0 0 14 0v-2M12 19v3m-4 0h8" /></>,
    menu: <><path d="M4 7h16M4 12h16M4 17h16" /></>,
    logout: <><path d="M10 17l5-5-5-5M15 12H3" /><path d="M12 3h6a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-6" /></>,
    plus: <><path d="M12 5v14M5 12h14" /></>,
    profile: <><circle cx="12" cy="8" r="4" /><path d="M5 21a7 7 0 0 1 14 0" /></>,
    route: <><circle cx="6" cy="6" r="2.5" /><circle cx="18" cy="18" r="2.5" /><path d="M8.5 6H14a4 4 0 0 1 0 8h-4a4 4 0 0 0 0 8h5.5" /></>,
    search: <><circle cx="10.8" cy="10.8" r="6.3" /><path d="m16 16 4 4" /></>,
    send: <><path d="m21 3-7.5 18-3.8-7.7L2 9.5 21 3Z" /><path d="M9.7 13.3 14 9" /></>,
    sparkles: <><path d="m12 3 1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2L12 3Z" /><path d="m19 14 1.1 2.9L23 18l-2.9 1.1L19 22l-1.1-2.9L15 18l2.9-1.1L19 14Z" /></>,
    stop: <><rect height="14" rx="2" width="14" x="5" y="5" /></>,
    more: <><circle cx="5" cy="12" r="1" /><circle cx="12" cy="12" r="1" /><circle cx="19" cy="12" r="1" /></>,
    retry: <><path d="M20 7v5h-5" /><path d="M4.9 9A7.5 7.5 0 0 1 18 6l2 6" /><path d="M4 17v-5h5" /><path d="M19.1 15A7.5 7.5 0 0 1 6 18l-2-6" /></>,
    moon: <><path d="M20.9 13A9 9 0 0 1 11 3.1 9 9 0 1 0 20.9 13Z" /></>,
    sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2m0 16v2M4.93 4.93l1.42 1.42m11.3 11.3 1.42 1.42M2 12h2m16 0h2M4.93 19.07l1.42-1.42m11.3-11.3 1.42-1.42" /></>,
  }

  return <svg {...sharedProps}>{paths[name] ?? paths.sparkles}</svg>
}

function createMessageId() {
  return globalThis.crypto?.randomUUID?.() ?? `${Date.now()}-${Math.random()}`
}

function floatToPcm16(samples, sampleRate) {
  const samplesPerOutput = sampleRate / 16000
  const outputLength = Math.floor(samples.length / samplesPerOutput)
  const output = new Int16Array(outputLength)
  for (let index = 0; index < outputLength; index += 1) {
    const firstSample = Math.floor(index * samplesPerOutput)
    const lastSample = Math.min(
      Math.floor((index + 1) * samplesPerOutput),
      samples.length,
    )
    let sum = 0
    for (let sourceIndex = firstSample; sourceIndex < lastSample; sourceIndex += 1) {
      sum += samples[sourceIndex]
    }
    const sample = Math.max(
      -1,
      Math.min(1, sum / Math.max(1, lastSample - firstSample)),
    )
    output[index] = sample < 0 ? sample * 0x8000 : sample * 0x7fff
  }
  return output.buffer
}

function pcmChunksToWav(chunks) {
  const dataLength = chunks.reduce((total, chunk) => total + chunk.byteLength, 0)
  const wav = new ArrayBuffer(44 + dataLength)
  const view = new DataView(wav)
  const writeText = (offset, text) => {
    for (let index = 0; index < text.length; index += 1) {
      view.setUint8(offset + index, text.charCodeAt(index))
    }
  }

  writeText(0, 'RIFF')
  view.setUint32(4, 36 + dataLength, true)
  writeText(8, 'WAVE')
  writeText(12, 'fmt ')
  view.setUint32(16, 16, true)
  view.setUint16(20, 1, true)
  view.setUint16(22, 1, true)
  view.setUint32(24, 16000, true)
  view.setUint32(28, 32000, true)
  view.setUint16(32, 2, true)
  view.setUint16(34, 16, true)
  writeText(36, 'data')
  view.setUint32(40, dataLength, true)

  const wavBytes = new Uint8Array(wav)
  let offset = 44
  chunks.forEach((chunk) => {
    const bytes = new Uint8Array(chunk)
    wavBytes.set(bytes, offset)
    offset += bytes.length
  })

  return new Blob([wav], { type: 'audio/wav' })
}

function capitalizeFirstLetter(value) {
  return value.charAt(0).toLocaleUpperCase() + value.slice(1)
}

function getStoredModelUsage() {
  const storedUsage = localStorage.getItem(MODEL_USAGE_STORAGE_KEY)
  if (!storedUsage) return {}

  try {
    const usage = JSON.parse(storedUsage)
    if (usage && typeof usage === 'object' && !Array.isArray(usage)) return usage
    console.error('[model usage] Stored usage has an invalid shape.')
    return {}
  } catch (error) {
    if (!(error instanceof SyntaxError)) throw error
    console.error('[model usage] Stored usage is not valid JSON.', error)
    return {}
  }
}

function getStoredModelUsageTotals() {
  const storedTotals = localStorage.getItem(MODEL_USAGE_TOTALS_STORAGE_KEY)
  if (!storedTotals) return {}

  try {
    const totals = JSON.parse(storedTotals)
    if (!totals || typeof totals !== 'object' || Array.isArray(totals)) {
      console.error('[model usage] Stored totals have an invalid shape.')
      return {}
    }

    return Object.fromEntries(
      Object.entries(totals).filter(([, usage]) => (
        usage
        && typeof usage === 'object'
        && Number.isSafeInteger(usage.inputTokens)
        && usage.inputTokens >= 0
        && Number.isSafeInteger(usage.outputTokens)
        && usage.outputTokens >= 0
      )),
    )
  } catch (error) {
    if (!(error instanceof SyntaxError)) throw error
    console.error('[model usage] Stored totals are not valid JSON.', error)
    return {}
  }
}

function getStoredModelSelection() {
  const storedSelection = localStorage.getItem(MODEL_SELECTION_STORAGE_KEY)
  if (!storedSelection) return { provider: 'gemini', model: '' }

  try {
    const selection = JSON.parse(storedSelection)
    if (
      selection
      && typeof selection === 'object'
      && !Array.isArray(selection)
      && typeof selection.provider === 'string'
      && typeof selection.model === 'string'
    ) {
      return { provider: selection.provider, model: selection.model }
    }

    console.error('[model selection] Stored selection has an invalid shape.')
    return { provider: 'gemini', model: '' }
  } catch (error) {
    if (!(error instanceof SyntaxError)) throw error
    console.error('[model selection] Stored selection is not valid JSON.', error)
    return { provider: 'gemini', model: '' }
  }
}

function parseModelUsage(usage) {
  if (!usage || typeof usage !== 'object') return null
  const {
    input_tokens: inputTokens,
    output_tokens: outputTokens,
    context_tokens: contextTokens,
    context_limit_tokens: contextLimitTokens,
  } = usage
  if (
    ![inputTokens, outputTokens, contextTokens, contextLimitTokens]
      .every((value) => Number.isSafeInteger(value) && value >= 0)
    || contextLimitTokens === 0
  ) {
    return null
  }
  return {
    inputTokens,
    outputTokens,
    contextTokens,
    contextLimitTokens,
    recordedAt: Date.now(),
  }
}

async function createConversation(branchId) {
  const response = await fetch(CONVERSATIONS_ENDPOINT, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ branch_id: branchId }),
  })
  const result = await response.json().catch(() => ({}))
  if (!response.ok || typeof result.conversation_id !== 'string') {
    throw new Error(result.detail || 'Could not start a new conversation.')
  }

  return {
    conversation_id: result.conversation_id,
    conversation_history: [],
    title: result.title || '',
    messages: [],
  }
}

async function listConversations(branchId) {
  const response = await fetch(
    `${CONVERSATIONS_ENDPOINT}?branch_id=${encodeURIComponent(branchId)}`,
  )
  const result = await response.json().catch(() => ({}))
  if (!response.ok || !Array.isArray(result.conversations)) {
    throw new Error(result.detail || 'Could not load conversation history.')
  }

  return result.conversations.map((conversation) => {
    const savedMessages = Array.isArray(conversation.messages)
      ? conversation.messages
      : []
    const messages = savedMessages.map((message) => ({
      id: createMessageId(),
      role: message.role,
      content: message.content,
      status: 'complete',
    }))

    return {
      conversation_id: conversation.conversation_id,
      title: conversation.title || '',
      messages,
      conversation_history: messages.map(({ role, content }) => ({ role, content })),
    }
  })
}

function getModelSelection(catalog, currentSelection = {}) {
  const providers = Array.isArray(catalog.providers) ? catalog.providers : []
  const provider = providers.find(
    (item) => item.id === currentSelection.provider && item.configured,
  ) ?? providers.find((item) => item.id === catalog.default_provider)
    ?? providers.find((item) => item.configured)
    ?? providers[0]

  if (!provider) return { provider: '', model: '' }

  const selectedModel = provider.models.find(
    (item) => item.id === currentSelection.model && item.selectable !== false,
  )

  return {
    provider: provider.id,
    model: selectedModel?.id
      ?? provider.default_model
      ?? provider.models.find((item) => item.selectable !== false)?.id
      ?? '',
  }
}

function ChatApp() {
  const [theme, setTheme] = useState(
    () => localStorage.getItem('aster-theme') === 'light' ? 'light' : 'dark',
  )
  const [branchProfile] = useState(getStoredBranchProfile)
  const [branchId] = useState(() => branchProfile?.branch_id ?? null)
  const [branchName] = useState(
    () => branchProfile?.branch_name || 'School workspace',
  )
  const [isProfileOpen, setIsProfileOpen] = useState(false)
  const [conversations, setConversations] = useState([])
  const [activeConversationId, setActiveConversationId] = useState(null)
  const [conversationSearch, setConversationSearch] = useState('')
  const [modelUsageByChat, setModelUsageByChat] = useState(getStoredModelUsage)
  const [modelUsageTotals, setModelUsageTotals] = useState(
    getStoredModelUsageTotals,
  )
  const [draft, setDraft] = useState('')
  const [isSending, setIsSending] = useState(false)
  const [isCreatingConversation, setIsCreatingConversation] = useState(false)
  const [conversationError, setConversationError] = useState('')
  const [conversationActionError, setConversationActionError] = useState('')
  const [openConversationMenuId, setOpenConversationMenuId] = useState(null)
  const [editingConversationId, setEditingConversationId] = useState(null)
  const [chatTitleDraft, setChatTitleDraft] = useState('')
  const [isUpdatingConversation, setIsUpdatingConversation] = useState(false)
  const [apiStatus, setApiStatus] = useState('checking')
  const [modelProviders, setModelProviders] = useState([])
  const [voiceModel, setVoiceModel] = useState(null)
  const [modelSelection, setModelSelection] = useState(getStoredModelSelection)
  const [modelCatalogLoaded, setModelCatalogLoaded] = useState(false)
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [isRecording, setIsRecording] = useState(false)
  const [isVoiceModeOpen, setIsVoiceModeOpen] = useState(false)
  const [isVoiceConnecting, setIsVoiceConnecting] = useState(false)
  const [isVoiceConnected, setIsVoiceConnected] = useState(false)
  const [isSpeaking, setIsSpeaking] = useState(false)
  const [voicePlaybackError, setVoicePlaybackError] = useState('')
  const [voiceStatus, setVoiceStatus] = useState('')
  const voiceErrorRef = useRef(false)
  const voiceStartTokenRef = useRef(0)
  const voiceReadyResolveRef = useRef(null)
  const voiceReadyRejectRef = useRef(null)
  const voiceSessionContextRef = useRef(null)
  const recordingChunksRef = useRef([])
  const voiceTurnCompleteRef = useRef(false)
  const voiceTurnHasAudioRef = useRef(false)
  const textareaRef = useRef(null)
  const chatAreaRef = useRef(null)
  const shouldAutoScrollRef = useRef(true)
  const activeRequestRef = useRef(null)
  const voiceRequestRef = useRef(null)
  const profileCloseButtonRef = useRef(null)
  const initialConversationPromiseRef = useRef(null)
  const voiceStartingRef = useRef(false)
  const voiceSocketRef = useRef(null)
  const voiceStreamRef = useRef(null)
  const voiceContextRef = useRef(null)
  const voiceSourceRef = useRef(null)
  const voiceProcessorRef = useRef(null)
  const voicePlaybackContextRef = useRef(null)
  const voicePlaybackSourcesRef = useRef(new Set())
  const nextPlaybackTimeRef = useRef(0)
  const activeAudioRef = useRef(null)
  const activeSpeechRef = useRef(null)

  useEffect(() => {
    if (!isProfileOpen) return undefined

    profileCloseButtonRef.current?.focus()
    const handleEscape = (event) => {
      if (event.key === 'Escape') setIsProfileOpen(false)
    }
    window.addEventListener('keydown', handleEscape)
    return () => window.removeEventListener('keydown', handleEscape)
  }, [isProfileOpen])

  useEffect(() => {
    localStorage.setItem('aster-theme', theme)
  }, [theme])

  useEffect(() => {
    localStorage.setItem(MODEL_USAGE_STORAGE_KEY, JSON.stringify(modelUsageByChat))
  }, [modelUsageByChat])

  useEffect(() => {
    localStorage.setItem(
      MODEL_USAGE_TOTALS_STORAGE_KEY,
      JSON.stringify(modelUsageTotals),
    )
  }, [modelUsageTotals])

  useEffect(() => {
    localStorage.setItem(
      MODEL_SELECTION_STORAGE_KEY,
      JSON.stringify(modelSelection),
    )
  }, [modelSelection])

  const activeConversation = conversations.find(
    (conversation) => conversation.conversation_id === activeConversationId,
  )
  const normalizedConversationSearch = conversationSearch.trim().toLocaleLowerCase()
  const filteredConversations = conversations.filter((conversation) => {
    const title = typeof conversation.title === 'string' ? conversation.title : ''
    if (!normalizedConversationSearch) return Boolean(title)

    const messageContent = (conversation.messages ?? [])
      .map((message) => message.content)
      .filter((content) => typeof content === 'string')
    return [title, ...messageContent].some((content) => (
      content.toLocaleLowerCase().includes(normalizedConversationSearch)
    ))
  })
  const messages = activeConversation?.messages ?? EMPTY_MESSAGES

  const checkApi = useCallback(async () => {
    const response = await fetch(HEALTH_ENDPOINT, {
      signal: AbortSignal.timeout(8000),
    })
    if (!response.ok) throw new Error('Unable to load AI options.')

    const catalog = await response.json()
    if (!Array.isArray(catalog.providers)) {
      throw new Error('The API did not return available AI providers.')
    }
    if (
      !catalog.voice_model
      || typeof catalog.voice_model.id !== 'string'
      || typeof catalog.voice_model.configured !== 'boolean'
    ) {
      console.warn('[voice] This API version does not report voice availability.')
      catalog.voice_model = {
        id: 'gemini-3.5-transcribe',
        name: 'Gemini 3.5 Transcribe + Gemini 3.8 Flash TTS',
        transcription_model: 'gemini-3.5-transcribe',
        tts_model: 'gemini-3.8-flash-tts',
        live_model: 'gemini-3.8-live',
        configured: false,
      }
    }

    return catalog
  }, [])

  useEffect(() => {
    let active = true
    if (!initialConversationPromiseRef.current) {
      initialConversationPromiseRef.current = (async () => {
        const savedConversations = await listConversations(branchId)
        if (savedConversations.length) return savedConversations
        return [await createConversation(branchId)]
      })()
    }
    initialConversationPromiseRef.current
      .then((loadedConversations) => {
        if (!active) return
        setConversations((current) => current.length ? current : loadedConversations)
        setActiveConversationId((current) => (
          current ?? loadedConversations[0].conversation_id
        ))
      })
      .catch((error) => {
        if (!active) return
        setConversationError(error.message)
      })

    checkApi()
      .then((catalog) => {
        if (!active) return
        setModelProviders(catalog.providers)
        setVoiceModel(catalog.voice_model)
        setModelSelection(getModelSelection(catalog, getStoredModelSelection()))
        setModelCatalogLoaded(true)
        setApiStatus('online')
      })
      .catch(() => {
        if (!active) return
        setModelCatalogLoaded(true)
        setApiStatus('offline')
      })

    return () => {
      active = false
    }
  }, [branchId, checkApi])

  useEffect(() => {
    const chatArea = chatAreaRef.current
    if (!chatArea || !messages.length || !shouldAutoScrollRef.current) return

    chatArea.scrollTo({
      top: chatArea.scrollHeight,
      behavior: 'smooth',
    })
  }, [messages])

  useEffect(() => {
    const textarea = textareaRef.current
    if (!textarea) return

    textarea.style.height = 'auto'
    textarea.style.height = `${Math.min(textarea.scrollHeight, 144)}px`
  }, [draft])

  useEffect(() => () => {
    activeRequestRef.current?.abort()
    voiceRequestRef.current?.abort()
    activeAudioRef.current?.pause()
    activeSpeechRef.current = null
    window.speechSynthesis?.cancel()
    voiceSocketRef.current?.close()
    voiceProcessorRef.current?.disconnect()
    voiceSourceRef.current?.disconnect()
    voiceStreamRef.current?.getTracks().forEach((track) => track.stop())
    void voiceContextRef.current?.close()
    voicePlaybackSourcesRef.current.forEach((source) => {
      source.onended = null
      source.stop()
    })
    void voicePlaybackContextRef.current?.close()
  }, [])

  const selectedProvider = modelProviders.find(
    (provider) => provider.id === modelSelection.provider,
  )
  const selectedModels = selectedProvider?.models ?? []
  const selectedModelInfo = selectedModels.find(
    (item) => item.id === modelSelection.model,
  )
  const selectedModelUsageKey = `${modelSelection.provider}:${modelSelection.model}`
  const selectedModelUsage = activeConversationId
    ? modelUsageByChat[activeConversationId]?.[selectedModelUsageKey]
    : null
  const branchModelUsageKey = `${branchId}:${selectedModelUsageKey}`
  const selectedModelAllChatsUsage = modelUsageTotals[branchModelUsageKey]
    ?? { inputTokens: 0, outputTokens: 0 }
  const selectedModelAllChatsTokens = (
    selectedModelAllChatsUsage.inputTokens
    + selectedModelAllChatsUsage.outputTokens
  )
  const contextLimitTokens = selectedModelInfo?.context_window_tokens
    ?? selectedModelUsage?.contextLimitTokens
  const contextTokensUsed = selectedModelAllChatsTokens
  const contextUsagePercent = contextLimitTokens
    ? (contextTokensUsed / contextLimitTokens) * 100
    : null
  const contextUsageLabel = contextUsagePercent === null
    ? 'Token usage unavailable for this model'
    : `All chats · ${contextTokensUsed.toLocaleString()} / ${
      contextLimitTokens.toLocaleString()
    } tokens`
  const contextUsagePercentageLabel = contextUsagePercent === null
    ? '--'
    : `${contextUsagePercent < 1
      ? contextUsagePercent.toFixed(2)
      : contextUsagePercent.toFixed(1)}%`
  const selectionReady = Boolean(
    modelCatalogLoaded
    && selectedProvider?.configured
    && selectedModels.some(
      (item) => item.id === modelSelection.model && item.selectable !== false,
    ),
  )
  const voiceReady = Boolean(voiceModel?.configured && selectionReady)

  const updateConversationMessages = useCallback((conversationId, update) => {
    setConversations((current) => current.map((conversation) => (
      conversation.conversation_id === conversationId
        ? { ...conversation, messages: update(conversation.messages) }
        : conversation
    )))
  }, [])

  const recordModelUsage = useCallback((conversationId, selection, rawUsage) => {
    const usage = parseModelUsage(rawUsage)
    if (!usage) return

    const usageKey = `${selection.provider}:${selection.model}`
    setModelUsageByChat((current) => ({
      ...current,
      [conversationId]: {
        ...current[conversationId],
        [usageKey]: usage,
      },
    }))
    const totalUsageKey = `${branchId}:${usageKey}`
    setModelUsageTotals((current) => {
      const previous = current[totalUsageKey]
        ?? { inputTokens: 0, outputTokens: 0 }
      return {
        ...current,
        [totalUsageKey]: {
          inputTokens: previous.inputTokens + usage.inputTokens,
          outputTokens: previous.outputTokens + usage.outputTokens,
        },
      }
    })
  }, [branchId])

  const playVoiceResponse = useCallback((url, traceId) => {
    activeAudioRef.current?.pause()
    activeSpeechRef.current = null
    window.speechSynthesis?.cancel()
    const audio = new Audio(url)
    activeAudioRef.current = audio
    const releaseAudioUrl = () => {
      if (url.startsWith('blob:')) URL.revokeObjectURL(url)
    }
    const reportPlaybackFailure = () => {
      setIsSpeaking(false)
      setVoicePlaybackError('Audio playback was blocked. Select play to listen.')
      releaseAudioUrl()
      console.warn('[voice] Browser could not play the response audio.', { traceId })
    }
    audio.onended = () => {
      if (activeAudioRef.current === audio) {
        activeAudioRef.current = null
        setIsSpeaking(false)
        setVoiceStatus('Reply complete. Tap Speak to EduPilot to ask again.')
        console.info('[voice] Response playback finished.', { traceId })
      }
      releaseAudioUrl()
    }
    audio.onerror = reportPlaybackFailure
    setIsSpeaking(true)
    setVoicePlaybackError('')
    setVoiceStatus('EduPilot is speaking…')
    console.info('[voice] Starting response playback.', { traceId })
    audio.play().catch(reportPlaybackFailure)
  }, [])

  const playGeneratedVoiceResponse = useCallback(async (
    audioBytes,
    traceId,
    startToken,
  ) => {
    const playbackContext = voicePlaybackContextRef.current
    if (!playbackContext) {
      throw new Error('Audio playback is not initialized.')
    }

    const decodeStartedAt = performance.now()
    await playbackContext.resume()
    const encodedAudio = audioBytes.buffer.slice(
      audioBytes.byteOffset,
      audioBytes.byteOffset + audioBytes.byteLength,
    )
    const audioBuffer = await playbackContext.decodeAudioData(encodedAudio)
    if (startToken !== voiceStartTokenRef.current) return
    console.info('[voice] Response audio decoded.', {
      traceId,
      decodeElapsedMs: Math.round(performance.now() - decodeStartedAt),
      audioDurationMs: Math.round(audioBuffer.duration * 1000),
    })

    const source = playbackContext.createBufferSource()
    source.buffer = audioBuffer
    source.connect(playbackContext.destination)
    voicePlaybackSourcesRef.current.add(source)
    const playbackStartedAt = performance.now()
    source.onended = () => {
      voicePlaybackSourcesRef.current.delete(source)
      if (voicePlaybackContextRef.current !== playbackContext) return
      setIsSpeaking(false)
      setVoiceStatus('Reply complete. Tap Speak to EduPilot to ask again.')
      console.info('[voice] Response playback finished.', {
        traceId,
        playbackElapsedMs: Math.round(performance.now() - playbackStartedAt),
      })
    }
    source.start()
    setIsSpeaking(true)
    setVoicePlaybackError('')
    setVoiceStatus('EduPilot is speaking…')
    console.info('[voice] Starting generated voice response playback.', {
      traceId,
      audioBytes: audioBytes.byteLength,
    })
  }, [])

  useEffect(() => {
    const conversation = conversations.find((item) => (
      item.messages.some((message) => message.status === 'revealing')
    ))
    const message = conversation?.messages.find(
      (item) => item.status === 'revealing',
    )
    if (!conversation || !message) return undefined

    const visibleLength = message.visibleLength ?? 0
    if (visibleLength >= message.content.length) {
      updateConversationMessages(conversation.conversation_id, (current) => (
        current.map((item) => (
          item.id === message.id
            ? { ...item, status: 'complete' }
            : item
        ))
      ))
      return undefined
    }

    const remaining = message.content.slice(visibleLength)
    const nextChunk = remaining.match(/^\s*\S+|^\s+/)?.[0] ?? remaining[0]
    const timeout = setTimeout(() => {
      updateConversationMessages(conversation.conversation_id, (current) => (
        current.map((item) => (
          item.id === message.id && item.status === 'revealing'
            ? { ...item, visibleLength: visibleLength + nextChunk.length }
            : item
        ))
      ))
    }, 35)

    return () => clearTimeout(timeout)
  }, [conversations, updateConversationMessages])

  const runAgent = useCallback(async (
    conversationId,
    assistantId,
    selection,
    conversationHistory,
  ) => {
    const controller = new AbortController()
    activeRequestRef.current = controller
    setIsSending(true)
    updateConversationMessages(conversationId, (current) => current.map((message) => (
      message.id === assistantId
        ? { ...message, content: '', status: 'loading' }
        : message
    )))

    const timeout = setTimeout(() => controller.abort(), 90000)

    try {
      const response = await fetch(CHAT_ENDPOINT, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          conversation_id: conversationId,
          conversation_history: conversationHistory,
          branch_id: branchId,
          provider: selection.provider,
          model: selection.model,
        }),
        signal: controller.signal,
      })
      const result = await response.json().catch(() => ({}))
      if (!response.ok) {
        throw new Error(result.detail || `The request failed (${response.status}).`)
      }
      if (typeof result.answer !== 'string' || !result.answer.trim()) {
        throw new Error('The assistant returned an empty response. Please try again.')
      }

      recordModelUsage(conversationId, selection, result.usage)

      setConversations((current) => current.map((conversation) => (
        conversation.conversation_id === conversationId
          ? {
            ...conversation,
            conversation_history: [
              ...(conversation.conversation_history ?? []),
              { role: 'assistant', content: result.answer },
            ],
            messages: conversation.messages.map((message) => (
              message.id === assistantId
                ? {
                  ...message,
                  content: result.answer,
                  status: 'revealing',
                  visibleLength: 0,
                }
                : message
            )),
          }
          : conversation
      )))
    } catch (error) {
      const content = controller.signal.aborted
        ? 'This request took too long or was cancelled. Please try again.'
        : error instanceof TypeError
          ? 'Could not connect to the AI service. Check that the backend is running, then try again.'
          : error.message || 'Something went wrong. Please try again.'

      updateConversationMessages(conversationId, (current) => current.map((message) => (
        message.id === assistantId
          ? { ...message, content, status: 'error' }
          : message
      )))
    } finally {
      clearTimeout(timeout)
      if (activeRequestRef.current === controller) {
        activeRequestRef.current = null
        setIsSending(false)
      }
    }
  }, [branchId, recordModelUsage, updateConversationMessages])

  const sendMessage = useCallback((value = draft) => {
    const query = value.trim()
    if (!query || isSending || isRecording || !selectionReady || !activeConversationId) return

    const assistantId = createMessageId()
    const userId = createMessageId()
    const selectedAI = { ...modelSelection }
    const conversationHistory = [
      ...(activeConversation?.conversation_history ?? []),
      { role: 'user', content: query },
    ]
    shouldAutoScrollRef.current = true
    setConversations((current) => current.map((conversation) => (
      conversation.conversation_id === activeConversationId
        ? {
          ...conversation,
          title: conversation.messages.length === 0
            ? query.slice(0, 255)
            : conversation.title,
          conversation_history: conversationHistory,
          messages: [
            ...conversation.messages,
            {
              id: userId,
              role: 'user',
              content: query,
              provider: selectedAI.provider,
              model: selectedAI.model,
            },
            {
              id: assistantId,
              role: 'assistant',
              content: '',
              status: 'loading',
              query,
              provider: selectedAI.provider,
              model: selectedAI.model,
            },
          ],
        }
        : conversation
    )))
    setDraft('')
    setSidebarOpen(false)
    runAgent(
      activeConversationId,
      assistantId,
      selectedAI,
      conversationHistory,
    )
  }, [
    activeConversation,
    activeConversationId,
    draft,
    isRecording,
    isSending,
    modelSelection,
    runAgent,
    selectionReady,
  ])

  const releaseCaptureAudio = useCallback(() => {
    if (voiceProcessorRef.current) {
      voiceProcessorRef.current.onaudioprocess = null
      voiceProcessorRef.current.disconnect()
      voiceProcessorRef.current = null
    }
    voiceSourceRef.current?.disconnect()
    voiceSourceRef.current = null
    voiceStreamRef.current?.getTracks().forEach((track) => track.stop())
    voiceStreamRef.current = null
    if (voiceContextRef.current) {
      void voiceContextRef.current.close()
      voiceContextRef.current = null
    }
    recordingChunksRef.current = []
  }, [])

  const releaseLiveAudio = useCallback(() => {
    releaseCaptureAudio()
    voicePlaybackSourcesRef.current.forEach((source) => source.stop())
    voicePlaybackSourcesRef.current.clear()
    if (voicePlaybackContextRef.current) {
      void voicePlaybackContextRef.current.close()
      voicePlaybackContextRef.current = null
    }
    nextPlaybackTimeRef.current = 0
  }, [releaseCaptureAudio])

  const finishVoiceTurnIfReady = useCallback(() => {
    if (
      !voiceTurnCompleteRef.current
      || voicePlaybackSourcesRef.current.size
    ) return
    setIsSpeaking(false)
    setIsSending(false)
    setVoiceStatus(
      voiceTurnHasAudioRef.current
        ? 'Reply complete. Tap Speak to EduPilot to ask again.'
        : 'No spoken audio was received. Tap Speak to EduPilot to try again.',
    )
  }, [])

  const endLiveVoiceSession = useCallback(() => {
    voiceStartTokenRef.current += 1
    voiceReadyRejectRef.current?.(new Error('Voice session closed.'))
    voiceReadyRejectRef.current = null
    voiceReadyResolveRef.current = null
    const socket = voiceSocketRef.current
    voiceSocketRef.current = null
    if (socket?.readyState === window.WebSocket.OPEN) {
      socket.send(JSON.stringify({ type: 'close' }))
      socket.close(1000)
    } else {
      socket?.close()
    }
    releaseLiveAudio()
    voiceSessionContextRef.current = null
    setIsVoiceConnecting(false)
    setIsVoiceConnected(false)
    setIsRecording(false)
    setIsSending(false)
    setIsSpeaking(false)
    setVoiceStatus('Voice session ended.')
  }, [releaseLiveAudio])

  const sendLiveVoiceTurn = useCallback(() => {
    const socket = voiceSocketRef.current
    if (!isRecording || socket?.readyState !== window.WebSocket.OPEN) return

    const audioChunks = [...recordingChunksRef.current]
    releaseCaptureAudio()
    setIsRecording(false)
    if (!audioChunks.length) {
      setVoiceStatus('No audio was recorded. Tap Speak to try again.')
      return
    }

    try {
      voiceTurnCompleteRef.current = false
      voiceTurnHasAudioRef.current = false
      setIsSending(true)
      setVoiceStatus('Sending your question…')
      audioChunks.forEach((chunk) => socket.send(chunk))
      socket.send(JSON.stringify({ type: 'send_turn' }))
    } catch (error) {
      setIsSending(false)
      setVoiceStatus(error.message || 'Could not send your question. Try again.')
    }
  }, [isRecording, releaseCaptureAudio])

  const startLiveVoiceRecording = useCallback(async () => {
    if (
      voiceStartingRef.current
      || isSending
      || isRecording
      || isSpeaking
      || !voiceReady
      || !activeConversationId
    ) return
    if (
      !navigator.mediaDevices?.getUserMedia
      || typeof window.AudioContext !== 'function'
      || typeof window.WebSocket !== 'function'
    ) {
      setVoiceStatus('Live voice is not supported by this browser.')
      return
    }

    const startToken = ++voiceStartTokenRef.current
    let stream
    voiceStartingRef.current = true
    setIsVoiceConnecting(true)
    try {
      activeAudioRef.current?.pause()
      activeAudioRef.current = null
      activeSpeechRef.current = null
      window.speechSynthesis?.cancel()
      setIsSpeaking(false)
      setVoicePlaybackError('')
      voiceErrorRef.current = false
      setVoiceStatus('Connecting to Gemini 3.8 Live…')

      const context = voiceSessionContextRef.current ?? {
        conversationId: activeConversationId,
        selection: { ...modelSelection },
      }
      voiceSessionContextRef.current = context
      if (!voicePlaybackContextRef.current) {
        voicePlaybackContextRef.current = new window.AudioContext()
      }
      await voicePlaybackContextRef.current.resume()
      if (startToken !== voiceStartTokenRef.current) return

      let socket = voiceSocketRef.current
      if (!socket) {
        const websocketBase = API_BASE_URL || window.location.origin
        const url = new URL('/api/voice/live', websocketBase)
        url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:'
        url.searchParams.set('conversation_id', context.conversationId)
        url.searchParams.set('branch_id', branchId)
        url.searchParams.set('provider', context.selection.provider)
        url.searchParams.set('model', context.selection.model)
        socket = new window.WebSocket(url)
        socket.binaryType = 'arraybuffer'
        voiceSocketRef.current = socket

        let sessionReady = false
        let resolveSessionReady
        let rejectSessionReady
        const serverReady = new Promise((resolve, reject) => {
          resolveSessionReady = resolve
          rejectSessionReady = reject
        })
        void serverReady.catch(() => {})
        voiceReadyResolveRef.current = () => {
          sessionReady = true
          resolveSessionReady()
          voiceReadyResolveRef.current = null
          voiceReadyRejectRef.current = null
        }
        voiceReadyRejectRef.current = (error) => {
          rejectSessionReady(error)
          voiceReadyResolveRef.current = null
          voiceReadyRejectRef.current = null
        }

        socket.onmessage = (event) => {
          let message
          try {
            message = JSON.parse(event.data)
          } catch (error) {
            if (!(error instanceof SyntaxError)) throw error
            console.error('[voice] Live service returned invalid JSON.', error)
            setVoiceStatus('The live voice service returned an invalid response.')
            return
          }

          if (message.type === 'ready') {
            setIsVoiceConnected(true)
            setVoiceStatus('Connected. Starting microphone…')
            voiceReadyResolveRef.current?.()
            return
          }
          if (message.type === 'agent_status') {
            setIsSending(true)
            setVoiceStatus('Checking with the school assistant…')
            return
          }
          if (message.type === 'input_transcription') return
          if (message.type === 'output_transcription') {
            setVoiceStatus('EduPilot is replying…')
            return
          }
          if (message.type === 'exchange') {
            const userMessageId = createMessageId()
            recordModelUsage(context.conversationId, context.selection, message.usage)
            setConversations((current) => current.map((conversation) => (
              conversation.conversation_id === context.conversationId
                ? {
                  ...conversation,
                  title: conversation.messages.length === 0
                    ? message.query.slice(0, 255)
                    : conversation.title,
                  conversation_history: [
                    ...(conversation.conversation_history ?? []),
                    { role: 'user', content: message.query },
                    { role: 'assistant', content: message.answer },
                  ],
                  messages: [...conversation.messages, {
                    id: userMessageId,
                    role: 'user',
                    content: message.query,
                    provider: message.provider,
                    model: message.model,
                  }],
                }
                : conversation
            )))
            shouldAutoScrollRef.current = true
            setVoiceStatus('EduPilot is preparing a spoken reply…')
            return
          }
          if (message.type === 'audio') {
            const playbackContext = voicePlaybackContextRef.current
            if (!playbackContext || typeof message.data !== 'string') return
            const audioBytes = Uint8Array.from(
              atob(message.data),
              (character) => character.charCodeAt(0),
            )
            const sampleCount = Math.floor(audioBytes.byteLength / 2)
            if (!sampleCount) return
            const declaredSampleRate = Number(
              message.mime_type?.match(/rate=(\d+)/i)?.[1],
            )
            const sampleRate = Number.isFinite(declaredSampleRate)
              && declaredSampleRate > 0
              ? declaredSampleRate
              : 24000
            const pcm = new DataView(
              audioBytes.buffer,
              audioBytes.byteOffset,
              audioBytes.byteLength,
            )
            const audioBuffer = playbackContext.createBuffer(
              1,
              sampleCount,
              sampleRate,
            )
            const channel = audioBuffer.getChannelData(0)
            for (let index = 0; index < sampleCount; index += 1) {
              channel[index] = pcm.getInt16(index * 2, true) / 32768
            }
            if (playbackContext.state !== 'running') {
              void playbackContext.resume().catch((error) => {
                console.error('[voice] Could not resume audio playback.', error)
                setVoicePlaybackError('Your browser could not play the spoken reply.')
                setVoiceStatus('Audio playback was blocked by the browser.')
              })
            }
            const sourceNode = playbackContext.createBufferSource()
            sourceNode.buffer = audioBuffer
            sourceNode.connect(playbackContext.destination)
            const startAt = Math.max(
              playbackContext.currentTime,
              nextPlaybackTimeRef.current,
            )
            nextPlaybackTimeRef.current = startAt + audioBuffer.duration
            voicePlaybackSourcesRef.current.add(sourceNode)
            sourceNode.onended = () => {
              voicePlaybackSourcesRef.current.delete(sourceNode)
              finishVoiceTurnIfReady()
            }
            sourceNode.start(startAt)
            voiceTurnHasAudioRef.current = true
            setIsSpeaking(true)
            setVoiceStatus('EduPilot is speaking…')
            return
          }
          if (message.type === 'turn_complete') {
            voiceTurnCompleteRef.current = true
            finishVoiceTurnIfReady()
            return
          }
          if (message.type === 'error') {
            voiceErrorRef.current = true
            setIsSending(false)
            setVoiceStatus(message.message || 'The live voice service failed.')
            if (!sessionReady) {
              voiceReadyRejectRef.current?.(
                new Error(message.message || 'The live voice service failed.'),
              )
            }
            return
          }
          console.warn('[voice] Ignoring unknown live event.', message.type)
        }

        socket.onclose = (event) => {
          if (voiceSocketRef.current !== socket) return
          voiceSocketRef.current = null
          if (!sessionReady) {
            voiceReadyRejectRef.current?.(
              new Error('The live voice connection ended before it was ready.'),
            )
          }
          releaseLiveAudio()
          voiceSessionContextRef.current = null
          setIsVoiceConnecting(false)
          setIsVoiceConnected(false)
          setIsRecording(false)
          setIsSending(false)
          setIsSpeaking(false)
          if (event.code !== 1000 && !voiceErrorRef.current) {
            setVoiceStatus('The live voice connection ended. Reopen voice to try again.')
          }
        }
        socket.onerror = () => {
          voiceErrorRef.current = true
          if (!sessionReady) {
            voiceReadyRejectRef.current?.(
              new Error('Could not connect to the live voice service.'),
            )
          } else {
            setVoiceStatus('Could not connect to the live voice service.')
          }
        }

        await new Promise((resolve, reject) => {
          const timeout = setTimeout(() => {
            reject(new Error('The live voice connection timed out.'))
          }, 35000)
          socket.addEventListener('open', () => {
            clearTimeout(timeout)
            resolve()
          }, { once: true })
          socket.addEventListener('error', () => {
            clearTimeout(timeout)
            reject(new Error('Could not connect to the live voice service.'))
          }, { once: true })
        })
        await serverReady
      } else if (socket.readyState !== window.WebSocket.OPEN) {
        throw new Error('The live voice session is no longer connected.')
      }
      if (startToken !== voiceStartTokenRef.current) return

      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      })
      if (startToken !== voiceStartTokenRef.current) {
        stream.getTracks().forEach((track) => track.stop())
        return
      }
      voiceStreamRef.current = stream
      const captureContext = new window.AudioContext()
      voiceContextRef.current = captureContext
      await captureContext.resume()
      if (startToken !== voiceStartTokenRef.current) return
      const source = captureContext.createMediaStreamSource(stream)
      const processor = captureContext.createScriptProcessor(4096, 1, 1)
      voiceSourceRef.current = source
      voiceProcessorRef.current = processor
      recordingChunksRef.current = []
      source.connect(processor)
      processor.connect(captureContext.destination)
      processor.onaudioprocess = (event) => {
        const output = event.outputBuffer.getChannelData(0)
        output.fill(0)
        recordingChunksRef.current.push(
          floatToPcm16(
            event.inputBuffer.getChannelData(0),
            captureContext.sampleRate,
          ),
        )
      }
      voiceTurnCompleteRef.current = false
      setIsVoiceConnecting(false)
      setIsVoiceConnected(true)
      setIsRecording(true)
      setVoiceStatus('Listening — speak, then tap Send question.')
      console.info('[voice] Listening for a voice turn.', {
        conversationId: context.conversationId,
        model: voiceModel.live_model,
      })
    } catch (error) {
      if (startToken !== voiceStartTokenRef.current) return
      stream?.getTracks().forEach((track) => track.stop())
      voiceReadyRejectRef.current?.(error)
      voiceReadyRejectRef.current = null
      voiceReadyResolveRef.current = null
      const socket = voiceSocketRef.current
      voiceSocketRef.current = null
      socket?.close()
      releaseLiveAudio()
      voiceSessionContextRef.current = null
      setIsRecording(false)
      setIsVoiceConnecting(false)
      setIsVoiceConnected(false)
      setVoiceStatus(
        error instanceof DOMException && error.name === 'NotAllowedError'
          ? 'Microphone access was denied. Allow microphone access and try again.'
          : error.message || 'Could not start live voice. Check your microphone and try again.',
      )
    } finally {
      voiceStartingRef.current = false
    }
  }, [
    activeConversationId,
    branchId,
    finishVoiceTurnIfReady,
    isRecording,
    isSending,
    isSpeaking,
    modelSelection,
    recordModelUsage,
    releaseLiveAudio,
    voiceModel,
    voiceReady,
  ])

  const startSeparateVoiceRecording = useCallback(async () => {
    if (
      voiceStartingRef.current
      || isSending
      || isRecording
      || isSpeaking
      || !voiceReady
      || !activeConversationId
    ) return
    if (
      !navigator.mediaDevices?.getUserMedia
      || typeof window.AudioContext !== 'function'
    ) {
      setVoiceStatus('Voice recording is not supported by this browser.')
      return
    }

    const startToken = ++voiceStartTokenRef.current
    let stream
    voiceStartingRef.current = true
    setIsVoiceConnecting(true)
    setVoiceStatus('Starting your microphone…')
    try {
      activeAudioRef.current?.pause()
      activeAudioRef.current = null
      activeSpeechRef.current = null
      window.speechSynthesis?.cancel()
      setVoicePlaybackError('')
      voiceErrorRef.current = false
      const previousContext = voiceSessionContextRef.current
      voiceSessionContextRef.current = {
        conversationId: activeConversationId,
        selection: { ...modelSelection },
        recordingStartedAt: performance.now(),
        conversationHistory: previousContext?.conversationId === activeConversationId
          ? previousContext.conversationHistory
          : activeConversation?.conversation_history ?? [],
      }
      if (!voicePlaybackContextRef.current) {
        voicePlaybackContextRef.current = new window.AudioContext()
      }
      await voicePlaybackContextRef.current.resume()
      if (startToken !== voiceStartTokenRef.current) return

      stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      })
      if (startToken !== voiceStartTokenRef.current) {
        stream.getTracks().forEach((track) => track.stop())
        return
      }
      voiceStreamRef.current = stream
      const captureContext = new window.AudioContext()
      voiceContextRef.current = captureContext
      await captureContext.resume()
      if (startToken !== voiceStartTokenRef.current) return

      const source = captureContext.createMediaStreamSource(stream)
      const processor = captureContext.createScriptProcessor(4096, 1, 1)
      voiceSourceRef.current = source
      voiceProcessorRef.current = processor
      recordingChunksRef.current = []
      source.connect(processor)
      processor.connect(captureContext.destination)
      processor.onaudioprocess = (event) => {
        event.outputBuffer.getChannelData(0).fill(0)
        recordingChunksRef.current.push(
          floatToPcm16(
            event.inputBuffer.getChannelData(0),
            captureContext.sampleRate,
          ),
        )
      }
      setIsVoiceConnecting(false)
      setIsVoiceConnected(true)
      setIsRecording(true)
      setVoiceStatus('Listening — speak, then tap Send question.')
      console.info('[voice] Recording a question for transcription.', {
        conversationId: activeConversationId,
      })
    } catch (error) {
      if (startToken !== voiceStartTokenRef.current) return
      stream?.getTracks().forEach((track) => track.stop())
      releaseCaptureAudio()
      setIsVoiceConnecting(false)
      setIsVoiceConnected(false)
      setIsRecording(false)
      setVoiceStatus(
        error instanceof DOMException && error.name === 'NotAllowedError'
          ? 'Microphone access was denied. Allow microphone access and try again.'
          : error.message || 'Could not start recording. Check your microphone and try again.',
      )
    } finally {
      voiceStartingRef.current = false
    }
  }, [
    activeConversation,
    activeConversationId,
    isRecording,
    isSending,
    isSpeaking,
    modelSelection,
    releaseCaptureAudio,
    voiceReady,
  ])

  const sendSeparateVoiceTurn = useCallback(async () => {
    if (!isRecording) return
    const startToken = voiceStartTokenRef.current
    const context = voiceSessionContextRef.current
    const audioChunks = [...recordingChunksRef.current]
    releaseCaptureAudio()
    setIsRecording(false)
    if (!audioChunks.length) {
      setVoiceStatus('No audio was recorded. Tap Speak to try again.')
      return
    }
    if (!context) {
      setVoiceStatus('Voice session expired. Close it and try again.')
      return
    }

    const controller = new AbortController()
    voiceRequestRef.current = controller
    setIsSending(true)
    setVoiceStatus('Transcribing your question and preparing a spoken reply…')
    const requestStartedAt = performance.now()
    const recordingDurationMs = context.recordingStartedAt
      ? Math.round(requestStartedAt - context.recordingStartedAt)
      : null
    let traceId = null
    try {
      const formData = new FormData()
      const audioEncodingStartedAt = performance.now()
      const wavAudio = pcmChunksToWav(audioChunks)
      const audioEncodingElapsedMs = Math.round(
        performance.now() - audioEncodingStartedAt,
      )
      formData.append('audio', wavAudio, 'voice-question.wav')
      formData.append('conversation_id', String(context.conversationId))
      formData.append('branch_id', String(branchId))
      formData.append('provider', context.selection.provider)
      formData.append('model', context.selection.model)
      formData.append(
        'conversation_history',
        JSON.stringify(context.conversationHistory ?? []),
      )
      console.info('[voice] Audio prepared for transcription.', {
        recordingDurationMs,
        audioBytes: wavAudio.size,
        encodingElapsedMs: audioEncodingElapsedMs,
      })

      const fetchStartedAt = performance.now()
      const response = await fetch(VOICE_ENDPOINT, {
        method: 'POST',
        body: formData,
        signal: controller.signal,
      })
      traceId = response.headers.get('X-Request-ID')
      console.info('[voice] Voice API response received.', {
        traceId,
        status: response.status,
        requestElapsedMs: Math.round(performance.now() - fetchStartedAt),
      })
      const responseParseStartedAt = performance.now()
      const result = await response.json().catch(() => ({}))
      console.info('[voice] Voice API response parsed.', {
        traceId: result.trace_id || traceId,
        parseElapsedMs: Math.round(performance.now() - responseParseStartedAt),
        totalRequestElapsedMs: Math.round(performance.now() - requestStartedAt),
      })
      if (!response.ok) {
        throw new Error(result.detail || `The voice request failed (${response.status}).`)
      }
      if (startToken !== voiceStartTokenRef.current) return
      if (typeof result.transcription !== 'string' || !result.transcription.trim()) {
        throw new Error('Speech recognition returned an empty transcription.')
      }
      if (typeof result.answer !== 'string' || !result.answer.trim()) {
        throw new Error('The school assistant returned an empty answer.')
      }

      const userMessageId = createMessageId()
      const conversationHistory = [
        ...(context.conversationHistory ?? []),
        { role: 'user', content: result.transcription },
        { role: 'assistant', content: result.answer },
      ]
      context.conversationHistory = conversationHistory
      setConversations((current) => current.map((conversation) => (
        conversation.conversation_id === context.conversationId
          ? {
            ...conversation,
            title: conversation.messages.length === 0
              ? result.transcription.slice(0, 255)
              : conversation.title,
            conversation_history: conversationHistory,
            messages: [...conversation.messages, {
              id: userMessageId,
              role: 'user',
              content: result.transcription,
              provider: context.selection.provider,
              model: context.selection.model,
            }],
          }
          : conversation
      )))
      shouldAutoScrollRef.current = true
      recordModelUsage(context.conversationId, context.selection, result.usage)

      if (result.speech_error || typeof result.audio_base64 !== 'string') {
        setIsSending(false)
        setVoicePlaybackError(
          result.speech_error || 'The spoken reply did not contain audio.',
        )
        setVoiceStatus('The answer is ready, but its audio could not be played.')
        return
      }

      const base64DecodeStartedAt = performance.now()
      const audioBytes = Uint8Array.from(
        atob(result.audio_base64),
        (character) => character.charCodeAt(0),
      )
      console.info('[voice] Response audio decoded from transfer format.', {
        traceId: result.trace_id,
        audioBytes: audioBytes.byteLength,
        decodeElapsedMs: Math.round(performance.now() - base64DecodeStartedAt),
      })
      try {
        await playGeneratedVoiceResponse(audioBytes, result.trace_id, startToken)
      } catch (error) {
        if (startToken !== voiceStartTokenRef.current) return
        setVoicePlaybackError('The spoken reply could not be played.')
        setVoiceStatus(error.message || 'Audio playback failed.')
      }
      setIsSending(false)
    } catch (error) {
      console.error('[voice] Voice turn failed.', {
        traceId,
        elapsedMs: Math.round(performance.now() - requestStartedAt),
        error,
      })
      if (startToken === voiceStartTokenRef.current && !controller.signal.aborted) {
        setIsSending(false)
        setVoiceStatus(error.message || 'Could not process your voice question.')
      }
    } finally {
      if (voiceRequestRef.current === controller) {
        voiceRequestRef.current = null
      }
    }
  }, [
    branchId,
    isRecording,
    playGeneratedVoiceResponse,
    recordModelUsage,
    releaseCaptureAudio,
  ])

  const startVoiceRecording = useCallback(() => (
    VOICE_PIPELINE === 'live'
      ? startLiveVoiceRecording()
      : startSeparateVoiceRecording()
  ), [startLiveVoiceRecording, startSeparateVoiceRecording])

  const sendVoiceTurn = useCallback(() => (
    VOICE_PIPELINE === 'live'
      ? sendLiveVoiceTurn()
      : sendSeparateVoiceTurn()
  ), [sendLiveVoiceTurn, sendSeparateVoiceTurn])

  const openVoiceMode = useCallback(() => {
    setIsVoiceModeOpen(true)
    setVoicePlaybackError('')
    setVoiceStatus('Starting your microphone…')
    void startVoiceRecording()
  }, [startVoiceRecording])

  const closeVoiceMode = useCallback(() => {
    voiceStartTokenRef.current += 1
    voiceRequestRef.current?.abort()
    voiceRequestRef.current = null
    const activeAudio = activeAudioRef.current
    activeAudio?.pause()
    if (activeAudio?.src.startsWith('blob:')) {
      URL.revokeObjectURL(activeAudio.src)
    }
    activeAudioRef.current = null
    voiceReadyRejectRef.current?.(new Error('Voice session closed.'))
    voiceReadyRejectRef.current = null
    voiceReadyResolveRef.current = null
    if (voiceSocketRef.current) endLiveVoiceSession()
    else {
      releaseLiveAudio()
      voiceSessionContextRef.current = null
      setIsVoiceConnecting(false)
      setIsVoiceConnected(false)
      setIsRecording(false)
      setIsSending(false)
      setIsSpeaking(false)
      setVoiceStatus('')
    }
    setIsVoiceModeOpen(false)
  }, [endLiveVoiceSession, releaseLiveAudio])

  const startNewChat = async () => {
    if (isCreatingConversation) return
    setIsCreatingConversation(true)
    setConversationError('')
    setConversationActionError('')
    setOpenConversationMenuId(null)
    setEditingConversationId(null)
    try {
      const conversation = await createConversation(branchId)
      console.info('[chat] Started new chat', {
        conversationId: conversation.conversation_id,
      })
      setConversations((current) => [conversation, ...current])
      setActiveConversationId(conversation.conversation_id)
      shouldAutoScrollRef.current = true
      setDraft('')
      setSidebarOpen(false)
      textareaRef.current?.focus()
    } catch (error) {
      setConversationError(error.message)
    } finally {
      setIsCreatingConversation(false)
    }
  }

  const selectConversation = (conversationId) => {
    setActiveConversationId(conversationId)
    setOpenConversationMenuId(null)
    setEditingConversationId(null)
    setDraft('')
    setConversationError('')
    shouldAutoScrollRef.current = true
    setSidebarOpen(false)
  }

  const saveConversationTitle = async (event, conversationId) => {
    event.preventDefault()
    if (isUpdatingConversation) return

    const title = chatTitleDraft.trim()
    const wordCount = title ? title.split(/\s+/).length : 0
    if (!wordCount || wordCount > 10) {
      setConversationActionError('A chat title must contain 1–10 words.')
      return
    }

    setIsUpdatingConversation(true)
    setConversationActionError('')
    try {
      const response = await fetch(
        `${CONVERSATIONS_ENDPOINT}/${encodeURIComponent(conversationId)}`,
        {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ branch_id: branchId, title }),
        },
      )
      const result = await response.json().catch(() => ({}))
      if (!response.ok || typeof result.title !== 'string') {
        throw new Error(result.detail || 'Could not rename this chat.')
      }

      setConversations((current) => current.map((conversation) => (
        conversation.conversation_id === conversationId
          ? { ...conversation, title: result.title }
          : conversation
      )))
      setEditingConversationId(null)
      setOpenConversationMenuId(null)
    } catch (error) {
      setConversationActionError(error.message || 'Could not rename this chat.')
    } finally {
      setIsUpdatingConversation(false)
    }
  }

  const removeConversation = async (conversation) => {
    if (isUpdatingConversation || isSending) return
    const confirmed = window.confirm(
      `Delete "${conversation.title}" and all its messages? This cannot be undone.`,
    )
    setOpenConversationMenuId(null)
    if (!confirmed) return

    setIsUpdatingConversation(true)
    setConversationActionError('')
    try {
      const response = await fetch(
        `${CONVERSATIONS_ENDPOINT}/${encodeURIComponent(conversation.conversation_id)}`
          + `?branch_id=${encodeURIComponent(branchId)}`,
        { method: 'DELETE' },
      )
      const result = await response.json().catch(() => ({}))
      if (!response.ok || result.deleted !== true) {
        throw new Error(result.detail || 'Could not delete this chat.')
      }

      const remainingConversations = conversations.filter(
        (item) => item.conversation_id !== conversation.conversation_id,
      )
      setConversations(remainingConversations)
      setModelUsageByChat((current) => {
        const next = { ...current }
        delete next[conversation.conversation_id]
        return next
      })
      setEditingConversationId(null)

      if (activeConversationId === conversation.conversation_id) {
        if (remainingConversations.length) {
          setActiveConversationId(remainingConversations[0].conversation_id)
        } else {
          setActiveConversationId(null)
          const replacement = await createConversation(branchId)
          setConversations([replacement])
          setActiveConversationId(replacement.conversation_id)
        }
      }
    } catch (error) {
      setConversationActionError(error.message || 'Could not delete this chat.')
    } finally {
      setIsUpdatingConversation(false)
    }
  }

  const handleChatAreaScroll = () => {
    const chatArea = chatAreaRef.current
    if (!chatArea) return

    const distanceFromBottom = (
      chatArea.scrollHeight - chatArea.scrollTop - chatArea.clientHeight
    )
    shouldAutoScrollRef.current = distanceFromBottom < 96
  }

  const refreshApiStatus = async () => {
    setApiStatus('checking')
    try {
      const catalog = await checkApi()
      setModelProviders(catalog.providers)
      setVoiceModel(catalog.voice_model)
      setModelSelection((current) => getModelSelection(catalog, current))
      setModelCatalogLoaded(true)
      setApiStatus('online')
    } catch {
      setModelCatalogLoaded(true)
      setApiStatus('offline')
    }
  }

  const handleProviderChange = (event) => {
    const provider = modelProviders.find((item) => item.id === event.target.value)
    if (!provider) return

    setModelSelection({
      provider: provider.id,
      model: provider.default_model ?? provider.models[0]?.id ?? '',
    })
  }

  const handleModelChange = (event) => {
    if (!selectedModels.some(
      (item) => item.id === event.target.value && item.selectable !== false,
    )) return

    setModelSelection((current) => ({ ...current, model: event.target.value }))
  }

  const handleSubmit = (event) => {
    event.preventDefault()
    sendMessage()
  }

  const handleKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      sendMessage()
    }
  }

  const handleLogout = () => {
    sessionStorage.removeItem(BRANCH_PROFILE_STORAGE_KEY)
    window.location.assign('/login')
  }

  const statusLabel = {
    checking: 'Checking API',
    online: 'API connected',
    offline: 'API offline',
  }[apiStatus]
  const voiceStage = isSpeaking
    ? 'speaking'
    : isSending
      ? 'thinking'
      : isRecording
        ? 'listening'
        : isVoiceConnecting
          ? 'connecting'
          : 'ready'
  const voiceHeading = {
    listening: 'I’m listening',
    thinking: 'Thinking through your question',
    speaking: 'EduPilot is speaking',
    connecting: 'Preparing your microphone',
    ready: 'Talk to EduPilot',
  }[voiceStage]
  const voiceInstruction = {
    listening: 'Speak your question, then tap Send question.',
    thinking: 'Transcribing your question and preparing a spoken reply.',
    speaking: 'Listen to the answer. You can ask another question when it finishes.',
    connecting: 'Allow microphone access to begin speaking.',
    ready: isVoiceConnected
      ? 'Tap Speak to EduPilot to ask another question.'
      : 'Tap Speak to EduPilot to connect and ask a question.',
  }[voiceStage]

  return (
    <div className="app-shell" data-theme={theme}>
      {sidebarOpen && (
        <button
          className="sidebar-backdrop"
          aria-label="Close navigation"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      <aside className={`sidebar ${sidebarOpen ? 'sidebar-open' : ''}`}>
        <div className="sidebar-scroll">
          <div className="brand">
            <img className="brand-logo" src="/agent-logo.png" alt="" />
            <div className="brand-copy">
              <span className="brand-name">EduPilot</span>
              <span className="brand-caption">SCHOOL MANAGEMENT AI</span>
            </div>
            <button
              className="icon-button sidebar-close"
              aria-label="Close navigation"
              onClick={() => setSidebarOpen(false)}
            >
              <Icon name="close" />
            </button>
          </div>


          <div className="workspace-label">WORKSPACE</div>
          <div className="workspace-card">
            <div className="workspace-avatar">S</div>
            <div className="workspace-copy">
              <strong>{branchName}</strong>
              <span
                title={
                  typeof branchProfile?.email === 'string'
                    ? branchProfile.email
                    : undefined
                }
              >
                {typeof branchProfile?.email === 'string'
                && branchProfile.email.trim()
                  ? branchProfile.email
                  : 'School management assistant'}
              </span>
            </div>
            <span className="workspace-indicator" aria-hidden="true" />
          </div>

          <div className="sidebar-section-label">RECENT CHATS</div>
          <button
            className="nav-item nav-new-chat"
            onClick={startNewChat}
            disabled={isCreatingConversation}
          >
            <Icon name="plus" size={17} />
            <span>New chat</span>
          </button>
          <label className="conversation-search">
            <Icon name="search" size={15} />
            <input
              type="search"
              aria-label="Search chats and messages"
              placeholder="Search chats or messages"
              value={conversationSearch}
              onChange={(event) => setConversationSearch(event.target.value)}
            />
          </label>
          {conversationActionError && (
            <div className="conversation-error" role="alert">
              {conversationActionError}
            </div>
          )}
          <div className="conversation-list" aria-label="Conversations">
            {filteredConversations.map((conversation) => (
              <div
                className={`conversation-list-row ${
                  conversation.conversation_id === activeConversationId
                    ? 'conversation-list-row-active'
                    : ''
                }`}
                key={conversation.conversation_id}
              >
                {editingConversationId === conversation.conversation_id ? (
                  <form
                    className="conversation-rename-form"
                    onSubmit={(event) => saveConversationTitle(
                      event,
                      conversation.conversation_id,
                    )}
                  >
                    <input
                      autoFocus
                      aria-label="Chat title"
                      maxLength={255}
                      value={chatTitleDraft}
                      onChange={(event) => setChatTitleDraft(event.target.value)}
                      onKeyDown={(event) => {
                        if (event.key === 'Escape') setEditingConversationId(null)
                      }}
                    />
                    <span className="conversation-title-limit">
                      {chatTitleDraft.trim()
                        ? chatTitleDraft.trim().split(/\s+/).length
                        : 0}/10 words
                    </span>
                    <div className="conversation-rename-actions">
                      <button
                        type="button"
                        onClick={() => setEditingConversationId(null)}
                        disabled={isUpdatingConversation}
                      >
                        Cancel
                      </button>
                      <button
                        type="submit"
                        disabled={
                          isUpdatingConversation
                          || !chatTitleDraft.trim()
                          || chatTitleDraft.trim().split(/\s+/).length > 10
                        }
                      >
                        Save
                      </button>
                    </div>
                  </form>
                ) : (
                  <>
                    <button
                      className={`conversation-list-item ${
                        conversation.conversation_id === activeConversationId
                          ? 'conversation-list-item-active'
                          : ''
                      }`}
                      onClick={() => selectConversation(conversation.conversation_id)}
                      title={capitalizeFirstLetter(conversation.title)}
                    >
                      <span>{capitalizeFirstLetter(conversation.title)}</span>
                    </button>
                    <button
                      className="conversation-menu-button"
                      aria-label={`Options for ${conversation.title}`}
                      aria-expanded={openConversationMenuId === conversation.conversation_id}
                      disabled={isUpdatingConversation || isSending}
                      onClick={() => setOpenConversationMenuId((current) => (
                        current === conversation.conversation_id
                          ? null
                          : conversation.conversation_id
                      ))}
                    >
                      <Icon name="more" size={17} />
                    </button>
                    {openConversationMenuId === conversation.conversation_id && (
                      <div className="conversation-context-menu" role="menu">
                        <button
                          role="menuitem"
                          onClick={() => {
                            setChatTitleDraft(conversation.title)
                            setEditingConversationId(conversation.conversation_id)
                            setOpenConversationMenuId(null)
                          }}
                        >
                          Rename title
                        </button>
                        <button
                          className="conversation-delete-action"
                          role="menuitem"
                          onClick={() => removeConversation(conversation)}
                        >
                          Delete chat
                        </button>
                      </div>
                    )}
                  </>
                )}
              </div>
            ))}
            {normalizedConversationSearch && !filteredConversations.length && (
              <p className="conversation-search-empty">
                No chats or messages match your search.
              </p>
            )}
          </div>

          <div className="sidebar-divider" />
          {/* <div className="sidebar-section-label flow-label">AGENT FLOW</div> */}
          {/* <div className="flow-list">
            <div className="flow-step">
              <span className="flow-step-icon"><Icon name="sparkles" size={14} /></span>
              <span>Understand intent</span>
            </div>
            <div className="flow-connector" />
            <div className="flow-step">
              <span className="flow-step-icon"><Icon name="route" size={14} /></span>
              <span>Choose relevant sources</span>
            </div>
            <div className="flow-connector" />
            <div className="flow-step">
              <span className="flow-step-icon"><Icon name="book" size={14} /></span>
              <span>Ground the response</span>
            </div>
          </div> */}

        </div>
        <div className="sidebar-footer">
          <div className="sidebar-status">
            <div className={`connection-dot connection-${apiStatus}`} />
            <span>{statusLabel}</span>
            <button
              className="refresh-status"
              onClick={refreshApiStatus}
              aria-label="Check API connection"
              title="Check API connection"
            >
              <Icon name="retry" size={14} />
            </button>
          </div>
          <button
            className="branch-profile-button"
            onClick={() => {
              setSidebarOpen(false)
              setIsProfileOpen(true)
            }}
          >
            <Icon name="profile" size={16} />
            <span>Branch profile</span>
          </button>
          <button
            className="logout-button"
            onClick={handleLogout}
          >
            <Icon name="logout" size={15} />
            <span>Log out</span>
          </button>
        </div>
      </aside>

      <main className="main-panel">
        <header className="topbar">
          <div className="topbar-left">
            <button
              className="icon-button mobile-menu"
              aria-label="Open navigation"
              onClick={() => setSidebarOpen(true)}
            >
              <Icon name="menu" />
            </button>
            {/* <div className="breadcrumb">
              <span>Workspace</span>
              <span className="breadcrumb-divider">/</span>
              <strong>AI assistant</strong>
            </div> */}
          </div>
          <div className="topbar-actions">
            <button
              className="theme-toggle"
              onClick={() => setTheme((current) => current === 'dark' ? 'light' : 'dark')}
              aria-label={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
              title={`Switch to ${theme === 'dark' ? 'light' : 'dark'} mode`}
            >
              <Icon name={theme === 'dark' ? 'sun' : 'moon'} size={16} />
              <span>{theme === 'dark' ? 'Light' : 'Dark'}</span>
            </button>
            {/* <div
              className={`status-pill status-${apiStatus}`}
              role="status"
              aria-label={statusLabel}
            >
              <span className="status-dot" />
              <span>{statusLabel}</span>
            </div> */}
            <button
              className="new-chat-button"
              onClick={startNewChat}
              disabled={isCreatingConversation}
              aria-label="Start a new chat"
            >
              <Icon name="plus" size={16} />
              <span>New chat</span>
            </button>
          </div>
        </header>

        <section
          ref={chatAreaRef}
          className={`chat-area ${messages.length ? 'chat-area-active' : ''}`}
          onScroll={handleChatAreaScroll}
        >
          {conversationError && (
            <div className="conversation-error" role="alert">{conversationError}</div>
          )}
          {messages.length === 0 ? (
            <div className="welcome-screen">
              <div className="welcome-orb" aria-hidden="true">
                <img className="welcome-logo" src="/agent-logo.png" alt="" />
              </div>
              <div className="welcome-eyebrow">
                <span className="eyebrow-line" />
                YOUR SCHOOL AI ASSISTANT
                <span className="eyebrow-line" />
              </div>
              <h1>School operations,<br /><span>in better flow.</span></h1>
              <p className="welcome-description">
                Ask a question in plain language. Your AI agent finds the right
                path and gives you a clear, grounded answer.
              </p>

              <div className="suggestion-grid">
                {prompts.map((prompt, index) => (
                  <button
                    className="suggestion-card"
                    key={prompt.title}
                    onClick={() => sendMessage(prompt.query)}
                    disabled={isSending || !selectionReady || !activeConversationId}
                    style={{ '--card-index': index }}
                  >
                    <span className="suggestion-icon"><Icon name={prompt.icon} size={17} /></span>
                    <span className="suggestion-content">
                      <strong>{prompt.title}</strong>
                      <span>{prompt.description}</span>
                    </span>
                    <span className="suggestion-arrow">↗</span>
                  </button>
                ))}
              </div>

              {/* <div className="privacy-note">
                <Icon name="check" size={14} />
                <span>The agent only answers with information available to it.</span>
              </div> */}
            </div>
          ) : (
            <div className="conversation" aria-live="polite">
              {messages.map((message) => (
                <article className={`message message-${message.role}`} key={message.id}>
                  {message.role === 'assistant' && (
                    <div className="assistant-avatar"><Icon name="sparkles" size={16} /></div>
                  )}
                  <div className="message-body">
                    <div className="message-meta">
                      <strong>{message.role === 'assistant' ? 'EduPilot' : 'You'}</strong>
                      {message.role === 'assistant' && message.status === 'complete' && (
                        <span className="answer-label"><Icon name="check" size={12} /> Grounded answer</span>
                      )}
                    </div>
                    {message.status === 'loading' ? (
                      <div className="thinking-card">
                        <span className="thinking-indicator"><i /><i /><i /></span>
                        <span>Thinking through your question…</span>
                      </div>
                    ) : (
                      <div
                        className={`message-content ${message.role === 'user' ? 'user-content' : ''} ${message.status === 'revealing' ? 'message-revealing' : ''}`}
                        role={message.status === 'error' ? 'alert' : undefined}
                      >
                        {message.status === 'revealing'
                          ? message.content.slice(0, message.visibleLength ?? 0)
                          : message.content}
                      </div>
                    )}
                    {message.audioError && (
                      <div className="voice-message-notice" role="status">
                        <span>{message.audioError}</span>
                        {message.audioUrl && (
                          <button
                            type="button"
                            onClick={() => playVoiceResponse(
                              message.audioUrl,
                              activeConversation,
                              activeConversationId,
                              message.id,
                            )}
                          >
                            Play response
                          </button>
                        )}
                      </div>
                    )}
                    {message.status === 'error' && (
                      <button
                        className="retry-button"
                        disabled={isSending || !activeConversationId}
                        onClick={() => runAgent(
                          activeConversationId,
                          message.id,
                          {
                            provider: message.provider ?? modelSelection.provider,
                            model: message.model ?? modelSelection.model,
                          },
                          activeConversation?.conversation_history ?? [],
                        )}
                      >
                        <Icon name="retry" size={14} />
                        Try again
                      </button>
                    )}
                  </div>
                </article>
              ))}
            </div>
          )}
        </section>

        <div className="composer-wrap">
          <form className="composer" onSubmit={handleSubmit}>
            <textarea
              ref={textareaRef}
              value={draft}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={handleKeyDown}
              placeholder="Ask anything about your school…"
              aria-label="Ask the AI assistant"
              maxLength={2000}
              rows={1}
              disabled={isSending || isRecording}
            />
            <div className="composer-bottom">
              <div className="model-selectors">
                <label className="model-selector">
                  <span className="model-selector-label">AI</span>
                  <select
                    aria-label="AI provider"
                    value={modelSelection.provider}
                    onChange={handleProviderChange}
                    disabled={!modelCatalogLoaded || isSending || isRecording}
                  >
                    {modelProviders.map((provider) => (
                      <option
                        key={provider.id}
                        value={provider.id}
                        disabled={!provider.configured}
                      >
                        {provider.name}{provider.configured ? '' : ' · key required'}
                      </option>
                    ))}
                    {!modelProviders.length && (
                      <option value="gemini">Load providers</option>
                    )}
                  </select>
                </label>
                <label className="model-selector model-selector-model">
                  <span className="model-selector-label">Model</span>
                  <select
                    aria-label="AI model"
                    value={modelSelection.model}
                    onChange={handleModelChange}
                    disabled={!selectionReady || isSending || isRecording}
                  >
                    {selectedModels.map((item) => (
                      <option
                        key={item.id}
                        value={item.id}
                        disabled={item.selectable === false}
                      >
                        {item.name}{item.reason ? ` · ${item.reason}` : ''}
                      </option>
                    ))}
                    {!selectedModels.length && (
                      <option value="">No models available</option>
                    )}
                  </select>
                </label>
              </div>
              <span className="composer-hint">
                <kbd>↵</kbd> to send <span className="hint-separator">·</span> <kbd>⇧ ↵</kbd> for a new line
              </span>
              <div className="composer-actions">
                <span className="character-count">{draft.length}/2000</span>
                <button
                  type="button"
                  className="voice-record-button"
                  disabled={
                    isSending || !voiceReady || !activeConversationId
                  }
                  aria-label="Start a voice conversation"
                  title={voiceReady
                    ? `Talk with EduPilot using ${voiceModel.name}`
                    : 'Configure Gemini and a text-agent provider to enable live voice'}
                  onClick={openVoiceMode}
                >
                  <Icon name="microphone" size={16} />
                </button>
                <button
                  type="submit"
                  className={`send-button ${draft.trim() && !isSending && selectionReady ? 'send-ready' : ''}`}
                  disabled={
                    !draft.trim()
                    || isSending
                    || isRecording
                    || !selectionReady
                    || !activeConversationId
                  }
                  aria-label="Send message"
                >
                  {isSending ? <span className="button-spinner" /> : <Icon name="send" size={17} />}
                </button>
              </div>
            </div>
            <div className="model-usage">
              <div className="model-usage-summary">
                <span>{contextUsageLabel}</span>
                <strong>{contextUsagePercentageLabel}</strong>
              </div>
              <div
                className="model-usage-track"
                role="progressbar"
                aria-label="All-chat token usage compared with the selected model context size"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.min(contextUsagePercent ?? 0, 100)}
                aria-valuetext={`${contextUsagePercentageLabel} of the model's per-request context size`}
              >
                <span
                  className="model-usage-fill"
                  style={{ width: `${Math.min(contextUsagePercent ?? 0, 100)}%` }}
                />
              </div>
              {selectedModelUsage && (
                <span className="model-usage-details">
                  This chat's latest request · input {selectedModelUsage.inputTokens.toLocaleString()}
                  {' · '}
                  output {selectedModelUsage.outputTokens.toLocaleString()}
                </span>
              )}
              {/* <span className="model-usage-total">
                The context size applies per request; this total is not a provider quota.
              </span> */}
            </div>
          </form>
          {voiceStatus && (
            <p className="voice-status" role="status">{voiceStatus}</p>
          )}
          <p className="composer-disclaimer">
            AI can make mistakes. Verify important school information.
          </p>
        </div>
        {isVoiceModeOpen && (
          <div className="voice-mode-backdrop">
            <section
              className="voice-mode-panel"
              role="dialog"
              aria-modal="true"
              aria-labelledby="voice-mode-title"
            >
              <header className="voice-mode-header">
                <div className="voice-mode-brand">
                  <img src="/agent-logo.png" alt="" />
                  <span className="voice-mode-brand-copy">
                    <strong>EduPilot voice</strong>
                    <span title={voiceModel?.name}>
                      {voiceModel?.name ?? 'Gemini Transcribe + Flash TTS'}
                    </span>
                  </span>
                </div>
                <span className="voice-mode-badge">
                  <span aria-hidden="true" />
                  Voice mode
                </span>
                <button
                  type="button"
                  className="icon-button"
                  aria-label="Close voice mode"
                  title="Close voice mode"
                  onClick={closeVoiceMode}
                >
                  <Icon name="close" />
                </button>
              </header>
              <div className={`voice-agent-orb voice-agent-orb-${voiceStage}`}>
                <span className="voice-agent-orb-ring voice-agent-orb-ring-outer" />
                <span className="voice-agent-orb-ring voice-agent-orb-ring-inner" />
                <img src="/agent-logo.png" alt="" />
              </div>
              <h2 id="voice-mode-title">{voiceHeading}</h2>
              <p className="voice-mode-instruction">{voiceInstruction}</p>
              <div
                className={`voice-waveform voice-waveform-${voiceStage}`}
                aria-hidden="true"
              >
                {Array.from({ length: 7 }, (_, index) => (
                  <span key={index} style={{ '--wave-index': index }} />
                ))}
              </div>
              <button
                type="button"
                className={`voice-mode-microphone ${isRecording ? 'voice-mode-microphone-send' : ''} voice-mode-microphone-${voiceStage}`}
                disabled={
                  isVoiceConnecting
                  || isSending
                  || isSpeaking
                  || (!isRecording && (!voiceReady || !activeConversationId))
                }
                aria-label={isRecording ? 'Send question' : 'Speak to EduPilot'}
                onClick={isRecording ? sendVoiceTurn : startVoiceRecording}
              >
                <Icon name={isRecording ? 'send' : 'microphone'} size={21} />
                <span>{isRecording ? 'Send question' : 'Speak to EduPilot'}</span>
              </button>
              {voiceStatus && (
                <p className="voice-mode-status" role="status">{voiceStatus}</p>
              )}
              {voicePlaybackError && (
                <p className="voice-mode-playback-error" role="alert">
                  {voicePlaybackError}
                </p>
              )}
              <p className="voice-mode-privacy">
                Your recognized question is saved; EduPilot replies by voice.
              </p>
              <button
                type="button"
                className="voice-mode-close-session"
                onClick={closeVoiceMode}
              >
                Close session
              </button>
            </section>
          </div>
        )}
      </main>
      {isProfileOpen && (
        <div
          className="profile-modal-backdrop"
          onClick={(event) => {
            if (event.target === event.currentTarget) setIsProfileOpen(false)
          }}
        >
          <section
            className="profile-modal"
            role="dialog"
            aria-modal="true"
            aria-labelledby="branch-profile-title"
          >
            <div className="profile-modal-heading">
              <div>
                <span className="profile-modal-eyebrow">WORKSPACE</span>
                <h2 id="branch-profile-title">Branch profile</h2>
              </div>
              <button
                ref={profileCloseButtonRef}
                className="icon-button"
                onClick={() => setIsProfileOpen(false)}
                aria-label="Close branch profile"
              >
                <Icon name="close" />
              </button>
            </div>
            {branchProfile ? (
              <dl className="profile-details">
                {[
                  // ['Branch ID', branchProfile.branch_id],
                  ['Branch name', branchProfile.branch_name],
                  ['Location', branchProfile.location],
                  ['Outlet ID', branchProfile.outlet_id],
                  ['Email', branchProfile.email],
                  ['Mobile number', branchProfile.mobile_number],
                  ['Status', branchProfile.status],
                  // ['Created at', branchProfile.created_at],
                  // ['Updated at', branchProfile.updated_at],
                ].map(([label, value]) => (
                  <div className="profile-field" key={label}>
                    <dt>{label}</dt>
                    <dd>
                      {value === null || value === undefined || value === ''
                        ? 'Not provided'
                        : value}
                    </dd>
                  </div>
                ))}
              </dl>
            ) : (
              <p className="profile-unavailable" role="alert">
                Branch details are unavailable. Sign out and sign in again to reload them.
              </p>
            )}
            <p className="profile-security-note">
              Passwords and other credentials are never displayed here.
            </p>
          </section>
        </div>
      )}
    </div>
  )
}

function LoginPage() {
  const theme = localStorage.getItem('aster-theme') === 'light' ? 'light' : 'dark'
  const [identifier, setIdentifier] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState('')
  const [isSubmitting, setIsSubmitting] = useState(false)

  const handleSubmit = async (event) => {
    event.preventDefault()
    if (isSubmitting) return

    setError('')
    setIsSubmitting(true)
    try {
      const response = await fetch(BRANCH_LOGIN_ENDPOINT, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          identifier: identifier.trim(),
          password,
        }),
      })
      const result = await response.json().catch(() => ({}))
      if (!response.ok) {
        throw new Error(result.detail || 'Could not sign in.')
      }
      if (
        !Number.isSafeInteger(result.branch_id)
        || result.branch_id <= 0
        || typeof result.branch_name !== 'string'
      ) {
        throw new Error('The server returned invalid branch login details.')
      }

      sessionStorage.setItem(BRANCH_PROFILE_STORAGE_KEY, JSON.stringify(result))
      window.location.assign('/')
    } catch (loginError) {
      setError(
        loginError instanceof TypeError
          ? 'Could not connect to the login service. Check that the backend is running.'
          : loginError.message || 'Could not sign in.',
      )
    } finally {
      setIsSubmitting(false)
    }
  }

  return (
    <main className="login-page" data-theme={theme}>
      <div className="login-card">
        <img className="brand-logo" src="/agent-logo.png" alt="" />
        <h1>Branch sign in</h1>
        <p>Sign in with your branch account.</p>
        <form className="login-form" onSubmit={handleSubmit}>
          <label htmlFor="branch-identifier">Branch email or mobile number</label>
          <input
            id="branch-identifier"
            name="identifier"
            type="text"
            autoComplete="username"
            value={identifier}
            onChange={(event) => setIdentifier(event.target.value)}
            required
            maxLength={255}
          />
          <label htmlFor="branch-password">Password</label>
          <input
            id="branch-password"
            name="password"
            type="password"
            autoComplete="current-password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            required
            maxLength={255}
          />
          {error && <div className="login-error" role="alert">{error}</div>}
          <button type="submit" disabled={isSubmitting}>
            {isSubmitting ? 'Signing in…' : 'Sign in'}
          </button>
        </form>
      </div>
    </main>
  )
}

function LoginRedirect() {
  useEffect(() => {
    window.location.replace('/login')
  }, [])

  return (
    <main className="login-page" aria-live="polite">
      <p>Redirecting to branch sign in…</p>
    </main>
  )
}

function App() {
  if (window.location.pathname === '/login') return <LoginPage />
  return getStoredBranchId() ? <ChatApp /> : <LoginRedirect />
}

export default App
