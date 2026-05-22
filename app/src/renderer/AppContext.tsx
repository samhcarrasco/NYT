import { createContext, useContext, useState, ReactNode } from 'react'

interface PendingQuery {
  query: string
}

interface AppContextValue {
  pendingQuery: PendingQuery | null
  setPendingQuery: (q: PendingQuery | null) => void
}

const AppContext = createContext<AppContextValue>({
  pendingQuery: null,
  setPendingQuery: () => {},
})

export function AppProvider({ children }: { children: ReactNode }) {
  const [pendingQuery, setPendingQuery] = useState<PendingQuery | null>(null)
  return (
    <AppContext.Provider value={{ pendingQuery, setPendingQuery }}>
      {children}
    </AppContext.Provider>
  )
}

export const useAppContext = () => useContext(AppContext)
