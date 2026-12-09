from __future__ import annotations

from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate

TERMS_EFFECTIVE_DATE = "13 August 2026"
TERMS_WEBSITE = "www.aitechhub.in"

TERMS_INTRODUCTION = [
    (
        "Important AI notice",
        "AI-generated responses, recommendations, scores, resume content, roadmaps and job-related information may be incomplete, outdated or incorrect. AI can make mistakes. Users must independently review and verify important information before relying on it or taking action.",
    ),
    (
        "Agreement",
        "These Terms and Conditions (\"Terms\") govern access to and use of the AI Tech Hub website, applications, tools, content and related services (collectively, the \"Services\"). By creating an account, uploading information, submitting a request, or otherwise using the Services, you agree to these Terms. If you do not agree, do not use the Services. AI Tech Hub may introduce, remove, test or modify features while development continues. Some features may be labelled beta, preview, experimental, coming soon or may operate with limited functionality.",
    ),
]

TERMS_SECTIONS = [
    (
        "1. About AI Tech Hub and the Services",
        "AI Tech Hub provides AI-assisted career, learning and technology services. Depending on availability, the Services may include:\n• AI chat, mentoring and educational guidance;\n• career roadmaps and learning recommendations;\n• resume building, resume parsing, rewriting, formatting and export tools;\n• ATS-style checks, resume scoring and resume-to-job comparisons;\n• job discovery, matching, tracking and links to third-party career pages;\n• AI product information, consultation chats and project-development inquiries; and\n• other tools, files, recommendations or content introduced from time to time.\nThe exact availability, output format and performance of any feature may change. We do not promise that every feature shown on the website or in demonstrations will always be available.",
    ),
    (
        "2. Eligibility and Accounts",
        "You must be legally capable of entering into these Terms. If you are under the legal age required in your jurisdiction, you may use the Services only with permission and supervision from a parent or lawful guardian.\nYou agree to provide accurate information, protect your login credentials and promptly notify us if you believe your account has been accessed without permission. You are responsible for activity performed through your account unless caused by our breach of applicable law.\nWe may refuse registration, suspend access or close an account when reasonably necessary to protect users, the Services, third parties or legal compliance.",
    ),
    (
        "3. AI-Generated Content and Limitations",
        "AI-assisted outputs are generated automatically and may not reflect professional human judgment. You acknowledge and agree that:\n• AI can misunderstand questions, resumes, job descriptions, documents, images, voice or other inputs;\n• outputs may contain factual, grammatical, technical, formatting or contextual mistakes;\n• similar or identical inputs may produce different outputs;\n• information may be incomplete, outdated, biased, unsuitable or not applicable to your circumstances;\n• AI-generated content may unintentionally resemble existing content; and\n• you are responsible for reviewing, correcting and approving content before using, publishing, downloading, sending or relying on it.\nThe Services do not provide legal, medical, financial, tax, immigration or other regulated professional advice. Obtain advice from a qualified professional when a decision may materially affect your rights, health, finances, employment or safety.",
    ),
    (
        "4. Development in Progress and Beta Features",
        "The Services are under active development. Bugs, interruptions, missing information, inaccurate results, broken links, incomplete workflows and compatibility issues may occur. Features may be updated, replaced, limited or discontinued without prior notice where reasonably necessary.\nYou should keep independent copies of important resumes, documents, application records and other materials. Do not use the Services as the only storage location for important information.\nIf you identify a mistake, broken feature, inaccurate output, security concern or other problem, please inform us through the Contact section of the website. When possible, include the affected page or feature, a description of the issue, steps to reproduce it and a screenshot that does not expose unnecessary sensitive information.",
    ),
    (
        "5. Career, Resume, ATS and Job-Search Disclaimer",
        "Career-related features are decision-support tools only. AI Tech Hub does not act as an employer, recruiter, placement agency or representative of any company unless expressly stated in a separate written agreement.\n• Resume scores and ATS checks are estimates and may not match the systems or decisions used by employers.\n• Resume suggestions do not guarantee that a resume is accurate, ATS-compatible, accepted or successful.\n• Job-match scores are estimates based on available resume and job information.\n• Job descriptions, salaries, locations, experience requirements, deadlines and availability may change or be incorrect.\n• A displayed job may be filled, closed, duplicated, expired or modified by the employer or job source.\n• You must verify each vacancy and application instruction on the employer's official career page before applying.\n• AI Tech Hub does not guarantee interviews, shortlisting, referrals, employment, compensation, admission, certification or any other outcome.\nNever submit false skills, experience, qualifications, achievements, employers, dates or metrics. You are solely responsible for the truthfulness and completeness of every resume, profile and application you submit.",
    ),
    (
        "6. User Inputs, Uploads and Generated Documents",
        "You may provide text, resumes, job descriptions, images, documents, profile information, chat messages and other material (\"User Content\"). You retain ownership of your User Content, subject to rights you grant us to operate the Services.\nYou grant AI Tech Hub a limited, non-exclusive right to host, process, reproduce, transform and transmit User Content only as reasonably necessary to provide, secure, maintain and improve the Services, subject to applicable law and our privacy practices.\nYou confirm that you have the right to provide User Content and that it does not unlawfully disclose another person's personal, confidential or copyrighted information. Do not upload passwords, banking credentials, government identification numbers, health records or other highly sensitive information unless a feature specifically requests it and provides appropriate safeguards.\nGenerated resumes, files and recommendations may require manual correction. Always inspect names, contact information, dates, links, formatting and factual claims before download or submission.",
    ),
    (
        "7. Acceptable Use",
        "You must not use the Services to:\n• violate any law, regulation, contractual obligation or third-party right;\n• impersonate another person or misrepresent qualifications, identity or authority;\n• generate or distribute unlawful, fraudulent, deceptive, abusive, discriminatory or harmful content;\n• upload malware or attempt to disrupt, overload, probe or bypass security controls;\n• scrape, copy, resell or commercially exploit the Services except as expressly permitted;\n• reverse engineer or attempt to extract models, prompts, source code or confidential system information except where the law expressly permits it;\n• use automated methods that create unreasonable traffic or violate third-party website terms; or\n• use job-search features to submit spam, fraudulent applications or unauthorized automated applications.",
    ),
    (
        "8. Third-Party Services and Links",
        "The Services may display or connect to third-party websites, job portals, company career pages, cloud services, AI providers, payment providers or other external services. These third parties operate under their own terms and privacy policies.\nAI Tech Hub does not control and is not responsible for third-party content, availability, security, hiring decisions, payments, data practices or actions. A link, integration or reference does not imply endorsement. Use third-party services at your own discretion and verify that you are on the correct official website before providing personal information or making payment.",
    ),
    (
        "9. Consultation and Development Requests",
        "Submitting a consultation chat, contact form or development inquiry does not create a binding project agreement and does not require AI Tech Hub to accept the work. Any scope, deliverables, price, timeline, support, ownership, confidentiality and payment terms for custom development must be confirmed in a separate written proposal, statement of work or contract.\nAutomated estimates, package descriptions or chatbot statements are preliminary unless expressly accepted in a separate written agreement by an authorized representative of AI Tech Hub.",
    ),
    (
        "10. Fees, Payments and Refunds",
        "Some Services may be free, limited, subscription-based or separately priced. Applicable prices, taxes, billing periods and feature limits will be shown before purchase or agreed in writing.\nUnless a specific refund policy or written project agreement states otherwise, payments for completed, delivered or consumed digital services may be non-refundable to the extent permitted by law. Nothing in these Terms limits mandatory consumer rights available under applicable law.",
    ),
    (
        "11. Intellectual Property",
        "AI Tech Hub and its licensors own the Services, branding, software, interface, designs, documentation and other protected materials, excluding User Content and third-party materials. These Terms grant you a limited, revocable, non-exclusive, non-transferable right to use the Services for their intended purpose.\nSubject to applicable law, third-party rights and these Terms, you may use and edit outputs generated for you. You are responsible for checking whether an output may infringe another person's rights before commercial publication or distribution.\nIf you provide feedback or suggestions, you permit us to use them without obligation or compensation, provided we do not publicly identify you without permission.",
    ),
    (
        "12. Privacy and Data Security",
        "Our handling of personal information is also governed by the privacy notice made available through the Services. The Services may process resume data, contact information, account details, conversations, uploaded files, preferences and usage information to provide requested functionality.\nNo internet or storage system is completely secure. We use reasonable safeguards appropriate to the Services, but we cannot guarantee absolute security. You should share only information necessary for the requested feature and remove unnecessary sensitive information from uploads.",
    ),
    (
        "13. Service Availability, Suspension and Termination",
        "We aim to keep the Services available but do not guarantee uninterrupted, error-free or permanent operation. Maintenance, updates, provider outages, network failures, legal requirements or security events may interrupt access.\nWe may restrict, suspend or terminate access when you breach these Terms, create risk or legal exposure, misuse the Services, fail to pay applicable fees, or when a feature is discontinued. Where appropriate and lawful, we may provide notice or an opportunity to correct the issue.\nYou may stop using the Services at any time. Account deletion and data-retention requests will be handled according to available account controls, applicable law and our privacy practices.",
    ),
    (
        "14. Disclaimers",
        "To the maximum extent permitted by applicable law, the Services are provided on an \"as is\" and \"as available\" basis. AI Tech Hub disclaims warranties of uninterrupted availability, error-free operation, fitness for a particular purpose, non-infringement and accuracy, except where such warranties cannot legally be excluded.\nNothing in these Terms excludes rights or remedies that cannot be excluded under applicable consumer-protection law.",
    ),
    (
        "15. Limitation of Liability",
        "To the maximum extent permitted by law, AI Tech Hub will not be liable for indirect, incidental, special, consequential, exemplary or punitive loss; loss of opportunities, employment, income, profits, data or reputation; or decisions made in reliance on AI-generated content, job information or third-party services.\nWhere liability cannot be excluded, AI Tech Hub's aggregate liability arising from the Services will be limited to the amount you paid to AI Tech Hub for the affected Service during the six months immediately preceding the event giving rise to the claim, or the minimum amount required by applicable law, whichever is greater.",
    ),
    (
        "16. Indemnity",
        "To the extent permitted by law, you agree to indemnify AI Tech Hub against third-party claims, losses and reasonable costs arising from your unlawful use of the Services, your User Content, your violation of these Terms or your infringement of another person's rights. This clause does not apply to losses caused by AI Tech Hub's own unlawful conduct.",
    ),
    (
        "17. Changes to These Terms",
        "We may update these Terms to reflect new features, legal requirements, security needs or business changes. The revised version will show a new effective date. If a change materially affects your rights, we will provide reasonable notice through the Services or another appropriate method where required by law. Continued use after the effective date constitutes acceptance of the revised Terms.",
    ),
    (
        "18. Governing Law and Disputes",
        "These Terms are governed by the laws of India, without limiting any mandatory rights that apply to you. Courts having lawful jurisdiction over the registered office of the operator of AI Tech Hub will have jurisdiction, subject to any mandatory consumer forum, arbitration or other dispute-resolution right available under applicable law.\nBefore starting formal proceedings, the parties should first attempt in good faith to resolve the dispute by contacting each other and allowing a reasonable time for response.",
    ),
    (
        "19. General Provisions",
        "If any provision of these Terms is held unenforceable, the remaining provisions will continue in effect. Failure to enforce a provision is not a waiver. You may not transfer your rights under these Terms without our written consent. We may transfer these Terms as part of a merger, restructuring, sale of business or transfer of the Services, subject to applicable law.\nThese Terms, together with any applicable privacy notice, payment terms and written service agreement, form the agreement governing your use of the Services. A separate written project agreement controls to the extent it expressly conflicts with these Terms for that project.",
    ),
    (
        "20. Contact and Reporting Mistakes",
        f"Questions about these Terms, reports of AI mistakes, inaccurate results, broken links, technical issues or suspected misuse may be submitted through the Contact section at {TERMS_WEBSITE}.\nPlease do not include unnecessary sensitive personal information in a bug report. We appreciate users informing us of mistakes while development is in progress and will review reasonable reports, but we cannot guarantee a specific response time or outcome.",
    ),
]


def terms_payload() -> dict:
    return {
        "title": "AI Tech Hub Terms and Conditions",
        "effective_date": TERMS_EFFECTIVE_DATE,
        "website": TERMS_WEBSITE,
        "introduction": [{"title": title, "body": body} for title, body in TERMS_INTRODUCTION],
        "sections": [{"title": title, "body": body} for title, body in TERMS_SECTIONS],
    }


def build_terms_pdf() -> bytes:
    output = BytesIO()
    document = SimpleDocTemplate(
        output,
        pagesize=A4,
        rightMargin=18 * mm,
        leftMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=18 * mm,
        title="AI Tech Hub Terms and Conditions",
        author="AI Tech Hub",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TermsTitle", parent=styles["Title"], alignment=TA_CENTER, textColor=colors.HexColor("#111827"), spaceAfter=10
    )
    meta_style = ParagraphStyle(
        "TermsMeta", parent=styles["Normal"], alignment=TA_CENTER, textColor=colors.HexColor("#4b5563"), spaceAfter=18
    )
    heading_style = ParagraphStyle(
        "TermsHeading", parent=styles["Heading2"], textColor=colors.HexColor("#312e81"), spaceBefore=10, spaceAfter=6
    )
    body_style = ParagraphStyle(
        "TermsBody", parent=styles["BodyText"], fontSize=9.5, leading=14, textColor=colors.HexColor("#1f2937"), spaceAfter=8
    )

    story = [
        Paragraph("AI TECH HUB", title_style),
        Paragraph("Terms and Conditions", title_style),
        Paragraph(f"Effective date: {TERMS_EFFECTIVE_DATE} &nbsp; | &nbsp; Website: {TERMS_WEBSITE}", meta_style),
    ]
    for heading, body in [*TERMS_INTRODUCTION, *TERMS_SECTIONS]:
        story.append(Paragraph(heading, heading_style))
        for paragraph in body.split("\n"):
            safe = paragraph.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            if safe.startswith("• "):
                safe = f"&bull; {safe[2:]}"
            story.append(Paragraph(safe, body_style))
    document.build(story)
    return output.getvalue()
