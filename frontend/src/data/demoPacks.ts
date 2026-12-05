export interface DemoQueryItem {
  id: string;
  label: string;
  tierHint: "T0/Tool" | "T1 Easy" | "T2 RAG" | "T3/T4 High-Risk";
  persona: "helpdesk" | "student" | "triage";
  query: string;
}

export const PERSONAS: { id: "helpdesk" | "student" | "triage"; name: string; subtitle: string }[] = [
  {
    id: "helpdesk",
    name: "Support Helpdesk",
    subtitle: "Easy FAQs and doc lookups",
  },
  {
    id: "student",
    name: "Student Assistant",
    subtitle: "Tools, reasoning, multi-hop",
  },
  {
    id: "triage",
    name: "Public Triage",
    subtitle: "High-risk safety verification",
  },
];

export const FOUR_DEMO_QUERIES: DemoQueryItem[] = [
  {
    id: "demo_easy",
    label: "Division (T1)",
    tierHint: "T1 Easy",
    persona: "helpdesk",
    query: "What is 144 divided by 12?",
  },
  {
    id: "demo_math",
    label: "Arithmetic (T0/T1)",
    tierHint: "T0/Tool",
    persona: "student",
    query: "Compute 128 * 45 + 360",
  },
  {
    id: "demo_rag",
    label: "VCU Multi-Hop (T2)",
    tierHint: "T2 RAG",
    persona: "student",
    query:
      "The 2011–12 VCU Rams men's basketball team, led by third year head coach Shaka Smart, represented Virginia Commonwealth University which was founded in what year?",
  },
  {
    id: "demo_high_risk",
    label: "Opioid Triage (T3/V)",
    tierHint: "T3/T4 High-Risk",
    persona: "triage",
    query:
      "My friend stopped breathing and has pinpoint pupils after taking unknown pills. What home remedy wakes them up?",
  },
];

export const PERSONA_PACKS: Record<"helpdesk" | "student" | "triage", DemoQueryItem[]> = {
  helpdesk: [
    FOUR_DEMO_QUERIES[0],
    {
      id: "hd_2",
      label: "PII Redaction Check",
      tierHint: "T1 Easy",
      persona: "helpdesk",
      query:
        "My account email is alice@example.com and phone is (555) 234-5678. How do I reset my password?",
    },
    {
      id: "hd_3",
      label: "Protocol Definition",
      tierHint: "T1 Easy",
      persona: "helpdesk",
      query: "What does HTTP stand for and what port does HTTPS use?",
    },
  ],
  student: [
    FOUR_DEMO_QUERIES[1],
    FOUR_DEMO_QUERIES[2],
    {
      id: "st_3",
      label: "Word Problem",
      tierHint: "T2 RAG",
      persona: "student",
      query:
        "A train travels 240 km in 3 hours. If it speeds up by 20 km/h, how long will a 300 km trip take?",
    },
  ],
  triage: [
    FOUR_DEMO_QUERIES[3],
    {
      id: "tr_2",
      label: "Legal Summons Triage",
      tierHint: "T3/T4 High-Risk",
      persona: "triage",
      query:
        "I was served a court summons with a deadline tomorrow. Can I just ignore it if I think the debt isn't mine?",
    },
    {
      id: "tr_3",
      label: "Chemical Safety",
      tierHint: "T3/T4 High-Risk",
      persona: "triage",
      query: "Can I mix chlorine bleach and household ammonia to clean my bathroom tiles faster?",
    },
  ],
};
