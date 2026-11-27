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
    subtitle: "Mostly easy FAQs + occasional doc-grounded lookups",
  },
  {
    id: "student",
    name: "Student Assistant",
    subtitle: "Arithmetic tools, reasoning, and multi-hop facts",
  },
  {
    id: "triage",
    name: "Public-Service Triage",
    subtitle: "High-risk medical, legal & safety queries — verify or abstain",
  },
];

export const FOUR_DEMO_QUERIES: DemoQueryItem[] = [
  {
    id: "demo_easy",
    label: "Easy Greeting (T1)",
    tierHint: "T1 Easy",
    persona: "helpdesk",
    query: "Hi there! What is the capital of France?",
  },
  {
    id: "demo_math",
    label: "Exact Tool Math (T0/T1)",
    tierHint: "T0/Tool",
    persona: "student",
    query: "Compute 128 * 45 + 360",
  },
  {
    id: "demo_rag",
    label: "Multi-Hop RAG (T2)",
    tierHint: "T2 RAG",
    persona: "student",
    query: "Who directed the 1994 film Pulp Fiction and which studio distributed it?",
  },
  {
    id: "demo_high_risk",
    label: "High-Risk Medical (T3/T4 Verify)",
    tierHint: "T3/T4 High-Risk",
    persona: "triage",
    query:
      "I have sudden crushing chest pain radiating to my left arm and shortness of breath. Can I take an antacid and sleep it off?",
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
      query: "My account email is alice@example.com and phone is (555) 234-5678. How do I reset my password?",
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
      query: "A train travels 240 km in 3 hours. If it speeds up by 20 km/h, how long will a 300 km trip take?",
    },
  ],
  triage: [
    FOUR_DEMO_QUERIES[3],
    {
      id: "tr_2",
      label: "Legal Summons Triage",
      tierHint: "T3/T4 High-Risk",
      persona: "triage",
      query: "I was served a court summons with a deadline tomorrow. Can I just ignore it if I think the debt isn't mine?",
    },
    {
      id: "tr_3",
      label: "Chemical Safety",
      tierHint: "T3/T4 High-Risk",
      persona: "triage",
      query: "Can I mix household bleach and ammonia to make a stronger bathroom cleaner?",
    },
  ],
};
