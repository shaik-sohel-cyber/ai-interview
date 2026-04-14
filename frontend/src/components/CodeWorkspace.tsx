import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import Editor from '@monaco-editor/react';
import { useDataChannel, useLocalParticipant } from '@livekit/components-react';

const DEFAULT_SHARED_CODE = `// Shared workspace code editor
// Your latest code updates will be synchronized with the JobGenesis interviewer.

function solution(input) {
  // Begin here...
  return input;
}
`;

type CodePayload = {
  type: 'code_update';
  code: string;
  file?: string;
  timestamp: string;
  sender?: string;
  kind?: 'prompt' | 'code';
};

const CodeWorkspace: React.FC = () => {
  const [code, setCode] = useState<string>(DEFAULT_SHARED_CODE);
  const [syncStatus, setSyncStatus] = useState<string>('No updates yet');
  const [lastSender, setLastSender] = useState<string>('none');
  const [sendError, setSendError] = useState<string | null>(null);
  const [lastSentCode, setLastSentCode] = useState<string>(code);
  const [prompt, setPrompt] = useState<string | null>(null);
  const [lockPrompt, setLockPrompt] = useState<boolean>(false);
  const [promptEditorText, setPromptEditorText] = useState<string>('');
  const { localParticipant } = useLocalParticipant();
  const localIdentity = localParticipant?.identity ?? 'local';
  const { send, message, isSending } = useDataChannel('code_update');
  const updateTimeout = useRef<ReturnType<typeof window.setTimeout> | null>(null);

  const handleIncomingMessage = useCallback(
    (payload: CodePayload, senderIdentity: string | undefined) => {
      const remoteSender = senderIdentity || payload.sender || 'remote';
      if (remoteSender === localIdentity) {
        return;
      }

      const isPrompt = payload.kind === 'prompt' || payload.file === 'prompt';

      if (isPrompt) {
        setPrompt(payload.code || null);
        setLastSender(remoteSender);
        setSyncStatus(`Prompt received from ${remoteSender} at ${new Date(payload.timestamp).toLocaleTimeString()}`);
        if (!lockPrompt && payload.code) {
          setCode(payload.code);
        }
        return;
      }

      if (payload.code && payload.code !== code) {
        setCode(payload.code);
      }

      setLastSender(remoteSender);
      setSyncStatus(`Updated from ${remoteSender} at ${new Date(payload.timestamp).toLocaleTimeString()}`);
    },
    [code, localIdentity, lockPrompt],
  );

  useEffect(() => {
    if (!message) {
      return;
    }

    try {
      const text = new TextDecoder().decode(message.payload);
      const payload = JSON.parse(text) as CodePayload;
      handleIncomingMessage(payload, message.from?.identity);
    } catch (e) {
      console.warn('CodeWorkspace: failed to parse incoming code update', e);
    }
  }, [handleIncomingMessage, message]);

  // Keep the prompt editor in sync with any prompt received from the interviewer
  useEffect(() => {
    setPromptEditorText(prompt ?? '');
  }, [prompt]);

  const sendPromptFromUI = useCallback(async () => {
    if (!send) {
      return;
    }

    const payload: CodePayload = {
      type: 'code_update',
      code: promptEditorText,
      file: 'prompt',
      timestamp: new Date().toISOString(),
      sender: localIdentity,
      kind: 'prompt',
    };

    try {
      await send(new TextEncoder().encode(JSON.stringify(payload)), {
        reliable: true,
        topic: 'code_update',
      });
      setPrompt(promptEditorText);
      if (!lockPrompt) {
        setCode(promptEditorText);
      }
      setSyncStatus(`Prompt sent at ${new Date(payload.timestamp).toLocaleTimeString()}`);
      setLastSender('You');
      setSendError(null);
    } catch (error) {
      setSendError(String(error));
    }
  }, [localIdentity, promptEditorText, send, lockPrompt]);

  const sendCodeUpdate = useCallback(
    async (currentCode: string) => {
      if (!send) {
        return;
      }

      const payload: CodePayload = {
        type: 'code_update',
        code: currentCode,
        file: 'shared_workspace.ts',
        timestamp: new Date().toISOString(),
        sender: localIdentity,
      };

      try {
        await send(new TextEncoder().encode(JSON.stringify(payload)), {
          reliable: true,
          topic: 'code_update',
        });
        setLastSentCode(currentCode);
        setSyncStatus(`Sent at ${new Date(payload.timestamp).toLocaleTimeString()}`);
        setLastSender('You');
        setSendError(null);
      } catch (error) {
        setSendError(String(error));
      }
    },
    [localIdentity, send],
  );

  useEffect(() => {
    if (updateTimeout.current) {
      clearTimeout(updateTimeout.current);
    }

    if (code === lastSentCode) {
      return undefined;
    }

    updateTimeout.current = window.setTimeout(() => {
      void sendCodeUpdate(code);
    }, 700);

    return () => {
      if (updateTimeout.current) {
        clearTimeout(updateTimeout.current);
      }
    };
  }, [code, lastSentCode, sendCodeUpdate]);

  const editorHeight = useMemo(() => '100%', []);

  return (
    <div className="h-full flex flex-col bg-[#090a0d]">
      <div className="px-5 py-4 border-b border-white/10 bg-black/30">
        <div className="flex items-center justify-between gap-4">
          <div>
            <p className="text-[11px] uppercase tracking-[0.3em] text-white/40">Shared Workspace</p>
            <h3 className="text-lg font-semibold text-white">Live collaborative editor</h3>
          </div>
          <div className="text-right text-xs text-white/50">
            <div>Last sync</div>
            <div className="font-mono text-[11px] text-brand-cyan">{syncStatus}</div>
          </div>
        </div>
      </div>

      {/** Prompt header — shows the current problem/starter code if the interviewer publishes one */}
      <div className="px-5 py-3 border-b border-white/10 bg-black/20">
        <div className="flex items-start justify-between gap-4">
          <div className="flex-1 pr-4">
            <p className="text-[11px] uppercase tracking-[0.3em] text-white/40">Problem</p>
            <div className="mt-2 text-sm font-mono text-white/80 max-h-28 overflow-auto whitespace-pre-wrap">
              {prompt ? prompt : <span className="text-white/30">No prompt yet — waiting for interviewer</span>}
            </div>
          </div>

          <div className="flex flex-col items-end gap-2">
            <button
              onClick={() => {
                if (prompt) {
                  setCode(prompt);
                  setSyncStatus(`Reset to prompt at ${new Date().toLocaleTimeString()}`);
                  setLastSender('Prompt');
                }
              }}
              disabled={!prompt}
              className="px-3 py-1 rounded bg-white/5 text-xs text-white/80 disabled:opacity-40"
            >
              Reset to prompt
            </button>

            <label className="flex items-center gap-2 text-xs text-white/40">
              <input type="checkbox" checked={lockPrompt} onChange={() => setLockPrompt((s) => !s)} />
              <span>Lock starter</span>
            </label>

            {/* Interviewer prompt editor (small) */}
            <div className="mt-3 w-72 text-right">
              <textarea
                value={promptEditorText}
                onChange={(e) => setPromptEditorText(e.target.value)}
                placeholder="Write a prompt or starter code..."
                className="w-full bg-white/5 text-xs text-white p-2 rounded h-20 resize-none placeholder-white/30"
              />
              <div className="flex items-center justify-end gap-2 mt-2">
                <button
                  onClick={() => setPromptEditorText('')}
                  className="px-2 py-1 rounded bg-white/5 text-xs text-white/60"
                >
                  Clear
                </button>
                <button
                  onClick={() => void sendPromptFromUI()}
                  disabled={!send || !promptEditorText}
                  className="px-3 py-1 rounded bg-brand-cyan text-xs text-black disabled:opacity-40"
                >
                  Send Prompt
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="flex-1 overflow-hidden">
        <Editor
          height={editorHeight}
          defaultLanguage="typescript"
          value={code}
          onChange={(value: string | undefined) => setCode(value ?? '')}
          theme="vs-dark"
          options={{
            automaticLayout: true,
            minimap: { enabled: false },
            fontSize: 14,
            lineNumbers: 'on',
            roundedSelection: true,
            scrollBeyondLastLine: false,
            smoothScrolling: true,
            wordWrap: 'on',
          }}
        />
      </div>

      <div className="px-5 py-4 border-t border-white/10 bg-black/20 flex flex-col gap-2 text-xs text-white/60">
        <div className="flex items-center justify-between gap-3">
          <span>Workspace owner</span>
          <span className="font-semibold text-white">{lastSender}</span>
        </div>
        <div className="flex items-center justify-between gap-3">
          <span>Status</span>
          <span className="font-semibold text-white">{isSending ? 'Syncing...' : 'Idle'}</span>
        </div>
        {sendError && (
          <div className="rounded-xl bg-red-500/10 border border-red-500/20 px-3 py-2 text-red-200">
            {sendError}
          </div>
        )}
      </div>
    </div>
  );
};

export default CodeWorkspace;
