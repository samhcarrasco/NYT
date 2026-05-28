export const QUICK_QUESTIONS = [
  "Can my landlord enter without notice?",
  "What are my rights if repairs aren't made?",
  "How much notice before eviction?",
  "Can my landlord raise rent mid-lease?",
] as const

interface ChatEmptyStateProps {
  onSelectQuestion: (question: string) => void
}

export default function ChatEmptyState({ onSelectQuestion }: ChatEmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center h-full px-6 py-12 text-center">
      {/* Hero icon */}
      <div
        aria-hidden="true"
        className="mb-6 flex items-center justify-center w-20 h-20 rounded-full bg-blue-50"
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          viewBox="0 0 24 24"
          fill="currentColor"
          className="w-10 h-10 text-blue-600"
          aria-hidden="true"
        >
          {/* House outline path (Heroicons home-solid) */}
          <path d="M11.47 3.84a.75.75 0 011.06 0l8.69 8.69a.75.75 0 101.06-1.06l-8.689-8.69a2.25 2.25 0 00-3.182 0l-8.69 8.69a.75.75 0 001.061 1.06l8.69-8.69z" />
          <path d="M12 5.432l8.159 8.159c.03.03.06.058.091.086v6.198c0 1.035-.84 1.875-1.875 1.875H15a.75.75 0 01-.75-.75v-4.5a.75.75 0 00-.75-.75h-3a.75.75 0 00-.75.75V21a.75.75 0 01-.75.75H5.625a1.875 1.875 0 01-1.875-1.875v-6.198a2.29 2.29 0 00.091-.086L12 5.432z" />
        </svg>
      </div>

      {/* Hero headline */}
      <h1 className="text-2xl font-bold text-gray-800 mb-3">
        Know Your Rights as a Tenant
      </h1>

      {/* Subtitle */}
      <p className="text-sm text-gray-500 max-w-sm mb-10 leading-relaxed">
        Get clear answers to your NYC tenant-rights questions — repairs, rent increases,
        evictions, lease terms, and more.
      </p>

      {/* Quick-question cards */}
      <div
        className="grid grid-cols-2 gap-3 w-full max-w-md"
        role="list"
        aria-label="Common tenant-rights questions"
      >
        {QUICK_QUESTIONS.map(question => (
          <button
            key={question}
            role="listitem"
            aria-label={`Ask: ${question}`}
            onClick={() => onSelectQuestion(question)}
            className="border border-gray-200 rounded-lg p-4 bg-white text-left text-sm text-gray-700 font-medium hover:border-blue-400 hover:shadow-sm hover:text-blue-700 transition-all cursor-pointer focus:outline-none focus:ring-2 focus:ring-blue-500"
          >
            {question}
          </button>
        ))}
      </div>
    </div>
  )
}
