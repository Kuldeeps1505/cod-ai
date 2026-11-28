import { Sparkles } from 'lucide-react';
import { assetUrl, type DesignReview } from '@/lib/api';
import ActionPanel from './ActionPanel';

export interface Message {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  imageUrl?: string;
  imageUrls?: string[];
  selectedImageIndex?: number;
  designReview?: DesignReview;
  designId?: string;
}

interface Props {
  msg: Message;
  isLoading: boolean;
  onRegenerate: () => void;
  onSelect: (index: number) => void;
  onSave?: (assetId: string) => void;
}

export default function ChatMessage({ msg, isLoading, onRegenerate, onSelect, onSave }: Props) {
  const selectedAsset = msg.imageUrls?.[msg.selectedImageIndex ?? 0];
  return (
    <div className={`flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
      <div className={`max-w-2xl rounded-2xl px-6 py-4 ${
        msg.role === 'user'
          ? 'bg-indigo-600 text-white shadow-md'
          : 'bg-white border border-gray-200 shadow-sm'
      }`}>
        <p className="whitespace-pre-wrap">{msg.text}</p>

        {msg.designReview && (
          <div className="mt-4 space-y-4 text-sm text-gray-800">
            {msg.imageUrl && (
              <img src={msg.imageUrl} alt="Uploaded design under review" className="max-h-96 w-full rounded-lg border border-gray-200 object-contain bg-gray-50" />
            )}
            <section className="rounded-lg border border-indigo-100 bg-indigo-50 p-4">
              <h3 className="font-semibold text-indigo-900">Summary</h3>
              <p className="mt-1">{msg.designReview.summary}</p>
              <h4 className="mt-3 font-semibold text-indigo-900">Current state</h4>
              <p className="mt-1">{msg.designReview.current_state}</p>
            </section>
            <section>
              <h3 className="font-semibold">Visible observations</h3>
              <ul className="mt-1 list-disc space-y-1 pl-5">
                {msg.designReview.visual_observations.map((item, index) => <li key={index}>{item}</li>)}
              </ul>
            </section>
            <section>
              <h3 className="font-semibold">Requirements check</h3>
              {msg.designReview.requirement_checks.length ? (
                <ul className="mt-1 space-y-2">
                  {msg.designReview.requirement_checks.map((item, index) => (
                    <li key={index} className="rounded-md border border-gray-200 p-2">
                      <span className="font-medium">{item.requirement} — {item.status}</span>
                      <p>{item.notes}</p>
                    </li>
                  ))}
                </ul>
              ) : <p className="mt-1 text-gray-600">No stated requirements were available to check.</p>}
            </section>
            <section>
              <h3 className="font-semibold">Suggested improvements</h3>
              <ul className="mt-1 space-y-2">
                {msg.designReview.feedback.map((item, index) => (
                  <li key={index} className="rounded-md border border-gray-200 p-2">
                    <span className="font-medium capitalize">{item.priority} priority: {item.suggestion}</span>
                    <p>{item.reason}</p>
                  </li>
                ))}
              </ul>
            </section>
            <section className="grid gap-3 sm:grid-cols-2">
              <div>
                <h3 className="font-semibold">Views identified</h3>
                <p>{msg.designReview.supplied_views.length ? msg.designReview.supplied_views.join(', ') : 'No view could be identified with confidence.'}</p>
              </div>
              <div>
                <h3 className="font-semibold">Constraints noted</h3>
                <p>{msg.designReview.constraints_provided.length ? msg.designReview.constraints_provided.join('; ') : 'No constraints were supplied.'}</p>
              </div>
              <div>
                <h3 className="font-semibold">Unknowns</h3>
                <ul className="list-disc pl-5">
                  {msg.designReview.unknowns.map((item, index) => <li key={index}>{item}</li>)}
                </ul>
              </div>
              <div>
                <h3 className="font-semibold">Limitations</h3>
                <ul className="list-disc pl-5">
                  {msg.designReview.limitations.map((item, index) => <li key={index}>{item}</li>)}
                </ul>
              </div>
            </section>
          </div>
        )}

        {/* Render Variations if available */}
        {msg.imageUrls && msg.imageUrls.length > 0 && (
          <div className="mt-4 bg-gray-50 rounded-xl p-4 border border-gray-100">
            {msg.imageUrls.length > 1 && (
              <div className="mb-4 flex items-center justify-between">
                <p className="text-sm font-semibold text-gray-700">Select a variation:</p>
                <button
                  onClick={onRegenerate}
                  disabled={isLoading}
                  className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-indigo-600 bg-indigo-50 border border-indigo-100 rounded-lg hover:bg-indigo-100 transition-colors disabled:opacity-50"
                >
                  <Sparkles className="w-3.5 h-3.5" />
                  Regenerate Variants
                </button>
              </div>
            )}
            {msg.imageUrls.length > 1 && (
              <div className="flex gap-3 overflow-x-auto pb-2 mb-4">
                  {msg.imageUrls.map((url, idx) => (
                    <button
                      key={idx}
                      onClick={() => onSelect(idx)}
                      className={`relative rounded-lg overflow-hidden border-2 transition-all shrink-0 ${
                        msg.selectedImageIndex === idx ? 'border-indigo-600 shadow-md scale-105' : 'border-transparent hover:border-gray-300 opacity-70 hover:opacity-100'
                      }`}
                    >
                      <img
                        src={assetUrl(url)}
                        alt={`Variation ${idx + 1}`}
                        className="w-24 h-24 object-cover"
                      />
                    </button>
                  ))}
                </div>
            )}

            <div className="border border-gray-200 rounded-xl overflow-hidden bg-white">
              <img
                src={assetUrl(msg.imageUrls[msg.selectedImageIndex || 0])}
                alt="Selected generated design"
                className="w-full h-auto"
              />
              <div className="p-4 border-t border-gray-100">
                <ActionPanel imagePath={msg.imageUrls[msg.selectedImageIndex || 0]} />
                {onSave && selectedAsset && <button disabled={isLoading} type="button" className="mt-3 text-sm text-indigo-700 underline"
                  onClick={() => onSave(selectedAsset)}>Save design as version</button>}
              </div>
            </div>
          </div>
        )}

        {/* Fallback for old single images */}
        {msg.imageUrl && !msg.imageUrls && !msg.designId && (
          <div className="mt-4 border rounded-xl overflow-hidden bg-gray-50 p-4">
            <img
              src={assetUrl(msg.imageUrl)}
              alt="Generated design"
              className="w-full max-w-md h-auto rounded-lg shadow-sm mb-4"
            />
            <ActionPanel imagePath={msg.imageUrl} />
          </div>
        )}
      </div>
    </div>
  );
}
