export interface Transaction {
  id: string;
  date: string;
  timestamp: number;
  description: string;
  category: string;
  amount: number;
  status: 'Paid' | 'Pending';
  icon: string;
}

export interface Budget {
  id: string;
  category: string;
  limit: number;
  spent: number;
  status: 'on track' | 'need attention';
  color: string; // Tailwind accent border / stroke color
  bgColor: string; // Tailwind background light tint
  icon: string;
}

export interface UserProfile {
  fullName: string;
  email: string;
  studentId: string;
  gradYear: string;
  avatar: string;
}

export interface ConnectedAccount {
  id: string;
  bankName: string;
  type: 'Checking' | 'Credit Card';
  lastFour: string;
  balance: number;
  status: 'ACTIVE' | 'INACTIVE';
  icon: string;
}

export interface RayConfig {
  proactiveAdvice: boolean;
  tone: 'Savvy Peer' | 'Formal Guide' | 'Strict Coach';
  autoRoundups: boolean;
  selectedProvider?: 'gemini' | 'claude' | 'openai';
  geminiApiKey?: string;
  claudeApiKey?: string;
  openaiApiKey?: string;
}

export interface NotificationPreferences {
  billDueDate: boolean;
  largeTransaction: boolean;
  weeklySpending: boolean;
  securityLogin: boolean;
}

export interface ChatMessage {
  id: string;
  sender: 'user' | 'ray';
  text: string;
  timestamp: number;
  dataImpact?: {
    budgetCategory: string;
    impactLabel: string; // "78% → 110%"
    isNegative: boolean;
    projectedBalance: number;
    verdict: string;
  } | null;
}
