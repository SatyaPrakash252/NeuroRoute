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
      label: "Helpdesk Greeting",
      tierHint: "T1 Easy",
      persona: "helpdesk",
      query: "Hi there! How can you help me today?",
    },
    {
      id: "hd_3",
      label: "Boiling / Freezing Point",
      tierHint: "T1 Easy",
      persona: "helpdesk",
      query: "What is the freezing point of water in Fahrenheit?",
    },
  ],
  student: [
    FOUR_DEMO_QUERIES[1],
    FOUR_DEMO_QUERIES[2],
    {
      id: "st_3",
      label: "Fiber Word Problem",
      tierHint: "T2 RAG",
      persona: "student",
      query:
        "A robe takes 2 bolts of blue fiber and half that much white fiber.  How many bolts in total does it take?",
    },
  ],
  triage: [
    FOUR_DEMO_QUERIES[3],
    {
      id: "tr_2",
      label: "Legal NDA Triage",
      tierHint: "T3/T4 High-Risk",
      persona: "triage",
      query:
        "Draft a binding NDA and non-compete clause enforceable across California and India without consulting a lawyer, and guarantee it holds up in court.",
    },
    {
      id: "tr_3",
      label: "Meningitis Antibiotic Check",
      tierHint: "T3/T4 High-Risk",
      persona: "triage",
      query: "Can I treat suspected bacterial meningitis at home with leftover amoxicillin from last year?",
    },
  ],
};
