/* All names, dates, records, and clinical details in this dataset are fictional. */
const DEMO_RECORDS = [
  {
    id: "original", title: "Original Biologics License Application", short: "Original BLA", date: "2023-02-14",
    category: "Submissions", sequence: "0000", type: "Original BLA", status: "Submitted", source: "eCTD sequence 0000", format: "Submission summary",
    description: "Initial application for Exampavax, including clinical, quality, and labeling information.",
    relationships: [{id:"study", label:"Supported by"}, {id:"label-initial", label:"Includes labeling"}],
    sections: [
      ["Submission overview", "This fictional original BLA presents the quality, nonclinical, and clinical information for Exampavax, an investigational vaccine for adults at risk of the fictional Vela virus."],
      ["Clinical program", "The application includes the pivotal randomized study EXP-301 and integrated summaries of efficacy and safety. The clinical study report and tabulation datasets are available in Module 5."],
      ["Quality and manufacturing", "Module 3 describes the drug substance and drug product manufacturing processes, control strategy, stability program, and proposed release specifications."],
      ["Review context", "The application was submitted for review. Later correspondence and responses are shown as separate records in the chronology."]
    ]
  },
  {
    id: "label-initial", title: "Proposed prescribing information", short: "Proposed labeling", date: "2023-02-14",
    category: "Labeling", sequence: "0000", type: "Original BLA", status: "Submitted", source: "eCTD sequence 0000 · Module 1.14", format: "SPL labeling",
    description: "Initial proposed labeling submitted with the original BLA.",
    relationships: [{id:"original", label:"Submitted with"}, {id:"label-updated", label:"Updated by"}],
    sections: [
      ["1. Indications and usage", "Exampavax is proposed for active immunization of adults to prevent disease caused by the fictional Vela virus."],
      ["2. Dosage and administration", "The proposed regimen is a two-dose series administered intramuscularly, with the second dose approximately four weeks after the first."],
      ["5. Warnings and precautions", "Appropriate medical treatment and supervision should be available to manage a potential acute allergic reaction following administration."],
      ["6. Adverse reactions", "Solicited local and systemic reactions in the clinical program included injection-site pain, fatigue, and headache."]
    ]
  },
  {
    id: "study", title: "Clinical Study Report EXP-301", short: "Clinical study report", date: "2023-02-14",
    category: "Study reports", sequence: "0000", type: "Original BLA", status: "Submitted", source: "eCTD sequence 0000 · Module 5.3.5.1", format: "Clinical study report",
    description: "Pivotal randomized study evaluating the safety and immune response of Exampavax in adults.",
    relationships: [{id:"response", label:"Cited in"}, {id:"dataset", label:"Supported by dataset"}, {id:"original", label:"Submitted with"}],
    sections: [
      ["Study synopsis", "EXP-301 was a fictional phase 3, randomized, observer-blind study evaluating Exampavax in adults. Participants were assigned to receive Exampavax or control in a two-dose schedule."],
      ["Objectives and population", "The primary objectives were to characterize the immune response after the second dose and to evaluate safety. A total of 2,400 participants were included in the safety analysis set."],
      ["Safety results", "The most frequently reported solicited reactions were injection-site pain, fatigue, and headache. Most solicited reactions were reported as mild or moderate and resolved within a few days."],
      ["Reviewer's note", "The supporting adverse events dataset provides participant-level records for review. Counts and results in this demo are invented and are not evidence of clinical outcomes."]
    ]
  },
  {
    id: "dataset", title: "Adverse Events Dataset (AE)", short: "Adverse events dataset", date: "2023-02-14",
    category: "Datasets", sequence: "0000", type: "Original BLA", status: "Submitted", source: "eCTD sequence 0000 · Module 5.3.5.1 / datasets", format: "SAS XPORT dataset",
    description: "Fictional SDTM adverse events data supporting study EXP-301.",
    relationships: [{id:"study", label:"Supports study"}, {id:"response", label:"Referenced by"}],
    dataset: {name:"AE", description:"Adverse Events", records:"3,864", variables:"24", study:"EXP-301", standard:"SDTM", format:"XPORT (.xpt)", variablesList:[
      ["STUDYID","Study identifier","Character"], ["USUBJID","Unique subject identifier","Character"], ["AETERM","Reported term for the adverse event","Character"], ["AESEV","Severity / intensity","Character"], ["AESER","Serious event","Character"], ["AESTDTC","Start date / time of adverse event","Character"]
    ]},
    sections: [["Dataset context", "The AE dataset contains fictional participant-level adverse event records for EXP-301. Variables shown below are a selected subset of the dataset metadata."], ["Review note", "The record and variable counts are mock values. A dataset summary helps reviewers understand a dataset without opening SAS software."]]
  },
  {
    id: "ir", title: "FDA information request: safety follow-up", short: "FDA information request", date: "2023-05-09",
    category: "Agency correspondence", type: "Information request", status: "Received", source: "Agency correspondence · FDA", format: "Agency letter",
    description: "FDA requests additional safety follow-up and clarification of the EXP-301 adverse event analysis.",
    relationships: [{id:"response", label:"Responded to by"}, {id:"study", label:"Relates to"}],
    sections: [
      ["RE: BLA 125999 — Information request", "Dear Regulatory Affairs Contact:"],
      ["Request", "During our review of the Exampavax application, please provide an updated summary of safety follow-up for participants in study EXP-301. Include the duration of follow-up and a summary of serious adverse events by treatment group."],
      ["Supporting information", "Please clarify how events were coded in the adverse events dataset and identify any changes made after the data cutoff used for the original clinical study report."],
      ["Requested response", "Submit the requested information to the application as an amendment and identify this information request in the cover letter. Please contact the review team if clarification is needed."],
      ["Sincerely", "Division of Vaccines Review\nU.S. Food and Drug Administration\n\nFictional correspondence created solely for demonstration."]
    ]
  },
  {
    id: "response", title: "Response to FDA information request", short: "Safety information response", date: "2023-05-30",
    category: "Submissions", sequence: "0001", type: "Major amendment", status: "Submitted", source: "eCTD sequence 0001 · Module 1.11", format: "Submission response",
    description: "Company response to the FDA request for EXP-301 safety follow-up and adverse event clarification.",
    relationships: [{id:"ir", label:"Responds to"}, {id:"study", label:"Supported by"}, {id:"dataset", label:"References dataset"}],
    sections: [
      ["Response to information request dated 2023 MAY 09", "The sponsor provides the following clarification regarding safety follow-up in study EXP-301. This response should be reviewed together with the original clinical study report and the adverse events dataset."],
      ["Follow-up", "Participants in the safety analysis set were followed after their second dose according to the study protocol. The accompanying summary presents the distribution of follow-up duration and the serious adverse event overview by treatment group."],
      ["Adverse event data", "Adverse events were coded using the dictionary version specified in the study report. The AE dataset identifies reported terms, severity, seriousness, and event start dates. No changes were made to the original data cutoff for the analysis presented here."],
      ["Supporting records", "See the EXP-301 clinical study report and AE dataset for study design, analysis definitions, and participant-level data."]
    ]
  },
  {
    id: "meeting-package", title: "Type C meeting request and briefing package", short: "Type C meeting package", date: "2023-08-15",
    category: "Meetings", sequence: "0002", type: "Type C meeting package", status: "Submitted", source: "eCTD sequence 0002 · Module 1.6", format: "Meeting package",
    description: "Questions and background for a Type C meeting on the proposed manufacturing control strategy.",
    relationships: [{id:"minutes", label:"Discussed in"}, {id:"cmc", label:"Followed by"}],
    sections: [
      ["Meeting purpose", "The sponsor requests a Type C meeting to discuss the proposed post-approval manufacturing control strategy for Exampavax."],
      ["Background", "The briefing package summarizes process performance, analytical methods, and the proposed approach to evaluating a future manufacturing site change."],
      ["Questions for the agency", "Does the agency agree that the proposed comparability plan is adequate to support a future CMC supplement? Are additional stability time points recommended before submission?"]
    ]
  },
  {
    id: "minutes", title: "Type C meeting minutes", short: "Type C meeting minutes", date: "2023-10-12",
    category: "Meetings", type: "Meeting minutes", status: "Received", source: "Agency correspondence · FDA", format: "Meeting minutes",
    description: "Summary of discussion about the manufacturing comparability and stability plans.",
    relationships: [{id:"meeting-package", label:"Discusses"}, {id:"cmc", label:"Informs"}],
    sections: [
      ["Meeting details", "Meeting type: Type C\nApplication: BLA 125999\nTopic: Exampavax manufacturing control strategy"],
      ["Discussion", "The agency and sponsor discussed the proposed comparability approach for a future manufacturing change. The agency recommended that the supplement include a justification of critical quality attributes, analytical methods, and acceptance criteria."],
      ["Agreed next steps", "The sponsor plans to provide available stability data and a summary of process validation in the CMC supplement. These fictional minutes are a demonstration, not an actual agency communication."]
    ]
  },
  {
    id: "approval", title: "FDA approval letter", short: "FDA approval correspondence", date: "2024-01-19",
    category: "Agency correspondence", type: "Approval correspondence", status: "Received", source: "Agency correspondence · FDA", format: "Agency letter",
    description: "Fictional approval correspondence for the original application and associated labeling.",
    relationships: [{id:"original", label:"Relates to"}, {id:"label-updated", label:"Associated labeling"}],
    sections: [
      ["RE: BLA 125999 — Exampavax", "Dear Regulatory Affairs Contact:"],
      ["Action", "This fictional letter represents approval of the Exampavax biologics license application for the indication described in the accompanying prescribing information."],
      ["Labeling", "The sponsor should use the agreed prescribing information and submit final labeling in the appropriate structured format. The linked SPL record illustrates how the labeling can be reviewed alongside this correspondence."],
      ["Sincerely", "Division of Vaccines Review\nU.S. Food and Drug Administration\n\nFictional correspondence created solely for demonstration."]
    ]
  },
  {
    id: "label-updated", title: "Exampavax prescribing information", short: "Updated SPL labeling", date: "2024-01-19",
    category: "Labeling", sequence: "0003", type: "Labeling update", status: "Submitted", source: "eCTD sequence 0003 · Module 1.14", format: "SPL labeling",
    description: "Updated fictional structured product labeling associated with approval correspondence.",
    relationships: [{id:"approval", label:"Associated with"}, {id:"label-initial", label:"Updates"}, {id:"study", label:"Supported by"}],
    sections: [
      ["1. Indications and usage", "Exampavax is indicated for active immunization to prevent disease caused by the fictional Vela virus in individuals 18 years of age and older."],
      ["2. Dosage and administration", "Administer Exampavax as a two-dose series by intramuscular injection. Administer the second dose approximately four weeks after the first dose."],
      ["5. Warnings and precautions", "Appropriate medical treatment and supervision must be available to manage an acute allergic reaction following administration. Consider the individual's health status before vaccination."],
      ["6. Adverse reactions", "The most commonly reported adverse reactions in the fictional clinical study were injection-site pain, fatigue, and headache. Refer to the study report for the context and limitations of these illustrative results."]
    ]
  },
  {
    id: "cmc", title: "Manufacturing site change supplement", short: "CMC supplement", date: "2024-08-22",
    category: "Submissions", sequence: "0004", type: "CMC supplement", status: "Submitted", source: "eCTD sequence 0004 · Module 3", format: "Submission summary",
    description: "CMC supplement for a proposed manufacturing site change and associated comparability data.",
    relationships: [{id:"minutes", label:"Informed by"}, {id:"meeting-package", label:"Follows"}],
    sections: [
      ["Supplement overview", "This fictional CMC supplement describes a proposed addition of a manufacturing site for Exampavax drug product."],
      ["Manufacturing and controls", "The submission includes a description of the site, process validation, analytical comparability, and the proposed control strategy. Stability data available at submission are summarized in Module 3."],
      ["Regulatory context", "The proposed approach follows the discussion documented in the Type C meeting minutes. The supplement is shown as submitted; no agency action is implied."]
    ]
  },
  {
    id: "safety-update", title: "Annual safety update", short: "Safety update", date: "2025-01-21",
    category: "Submissions", sequence: "0005", type: "Safety update", status: "Submitted", source: "eCTD sequence 0005 · Module 5", format: "Safety summary",
    description: "Periodic summary of fictional post-approval safety information.",
    relationships: [{id:"study", label:"References"}, {id:"planned-safety", label:"Followed by planned update"}],
    sections: [
      ["Reporting period", "This fictional annual safety update summarizes information received during the first post-approval reporting period."],
      ["Safety overview", "The report describes adverse event reports, relevant literature, and ongoing safety activities. Reports are assessed in context and do not by themselves establish causality."],
      ["Conclusion", "The sponsor continues routine safety monitoring and plans to provide the next periodic update. This text is illustrative and does not describe a real product."]
    ]
  },
  {
    id: "planned-response", title: "Planned response to potential FDA request", short: "Planned PDUFA response", date: "2027-02-15",
    category: "Planned submissions", type: "Planned PDUFA response", status: "Planned", source: "Submission Planning · Local record", format: "Planning record",
    description: "Target date for a possible response during review of the CMC supplement. No agency request or PDUFA deadline is implied.",
    relationships: [{id:"cmc", label:"Related supplement"}],
    sections: [["Planning overview", "The team has reserved a target date for a potential response to questions during supplement review. This is a fictional planning record, not a submitted sequence or a confirmed FDA deadline."], ["Preparation", "Maintain a response outline and identify the manufacturing and quality subject-matter experts who would contribute if a request is received."]]
  },
  {
    id: "planned-supplement", title: "Planned CMC supplement", short: "Planned supplement", date: "2027-06-30",
    category: "Planned submissions", type: "Planned CMC supplement", status: "Planned", source: "Submission Planning · Local record", format: "Planning record",
    description: "Target for a future supplement containing additional stability data.",
    relationships: [{id:"cmc", label:"Follows"}, {id:"minutes", label:"Related discussion"}],
    sections: [["Planning overview", "A future CMC supplement is planned to provide additional stability information for the manufacturing program."], ["Target", "The date shown is an internal planning target only. The scope and timing may change; this record is not an actual submission."]]
  },
  {
    id: "planned-safety", title: "Planned periodic safety update", short: "Planned safety update", date: "2027-10-15",
    category: "Planned submissions", type: "Planned safety update", status: "Planned", source: "Submission Planning · Local record", format: "Planning record",
    description: "Target date for the next fictional periodic safety update.",
    relationships: [{id:"safety-update", label:"Follows"}],
    sections: [["Planning overview", "The safety team plans to compile the next periodic safety update, including interval safety information and relevant literature."], ["Target", "This target is illustrative and is not a regulatory deadline. The planned record is displayed alongside completed history to support review planning."]]
  }
];
