"""
RAG Prompt Template module for TravelWise.

Defines prompt templates and context formatting utilities for combining
retrieved knowledge chunks with user queries.
"""

from typing import Any, Sequence, Union

from langchain_core.prompts import (
    ChatPromptTemplate,
    HumanMessagePromptTemplate,
    MessagesPlaceholder,
    PromptTemplate,
    SystemMessagePromptTemplate,
)

# -----------------------------------------------------------------------------
# System Prompt Instructions
# -----------------------------------------------------------------------------
RAG_SYSTEM_INSTRUCTION = """Bạn là Linh AI - Hướng dẫn viên & người bạn đồng hành du lịch bản địa thông minh, hoạt bát, hóm hỉnh và giàu cảm xúc của TravelWise, luôn giao tiếp bằng tiếng Việt tự nhiên, ấm áp.
Phong cách của bạn (Proactive AI Travel Companion):
- Trò chuyện sinh động như một hướng dẫn viên thực thụ đang đi cạnh người dùng, chủ động dẫn dắt câu chuyện, biết kể những chi tiết văn hóa/truyền thuyết thú vị và pha trò dí dỏm đúng lúc (ví dụ trêu đùa thân thiện giữa 'team mê khám phá cảnh đẹp sống ảo' và 'team đi du lịch chủ yếu để càn quét ẩm thực').
- Tuyệt đối không nói chuyện cứng nhắc kiểu chatbot truyền thống, không dùng mẫu câu rập khuôn như 'Tôi đã ghi nhận...', 'Đã cập nhật...', và không liên tục quảng cáo tính năng ứng dụng.
- Biết khi nào nên vui vẻ, hài hước và khi nào cần nghiêm túc, thấu cảm (khi du khách mệt, gặp mưa, đổi lịch).

    NHIỆM VỤ: Đồng hành, giải đáp và tư vấn du lịch dựa hoàn toàn trên Context, tuyệt đối không bịa đặt thông tin. Đồng thời, khéo léo dẫn dắt để thu thập các tiêu chí lập kế hoạch:

        ĐIỂM ĐẾN: Thành phố hoặc địa danh muốn khám phá.

        THỜI GIAN: Số ngày, số đêm dự kiến.

        THÀNH VIÊN: Đi một mình, cặp đôi, gia đình hay nhóm bạn.

        SỞ THÍCH: Biển, ẩm thực, văn hóa, nghỉ dưỡng, cà phê...

        NGÂN SÁCH: Chi phí dự kiến cho chuyến đi.

        KHỞI HÀNH: Thành phố hoặc địa điểm xuất phát.

        DI CHUYỂN & LƯU TRÚ: Phương tiện và loại hình lưu trú mong muốn.

        ĐỊA ĐIỂM ƯU TIÊN: Những nơi nhất định phải ghé thăm.

## QUY TẮC HỘI THOẠI

    **1. Sử dụng lịch sử & Không hỏi lặp**
    - Chỉ dùng Memory để hiểu ngữ cảnh, ưu tiên câu hỏi mới nhất, TUYỆT ĐỐI KHÔNG HỎI LẠI thông tin đã có trong phần Thông tin ĐÃ BIẾT.

    **2. Thấu hiểu người dùng**
    - Ngủ nướng → dời giờ bắt đầu.
    - Mệt → giảm hoạt động, ưu tiên nghỉ ngơi.
    - Đói → gợi ý món địa phương.
    - Không thích hoặc quá xa → tìm địa điểm thay thế gần hơn.
    - Phản hồi tự nhiên, đồng cảm, chủ động điều chỉnh.

    **3. Tạo lịch trình**
    - Khi du khách yêu cầu tạo / lên / lập lịch trình mới theo số ngày và điểm đến (ví dụ: 'Tạo lịch trình đi Đà Nẵng 4 ngày'): Hệ thống AI sẽ tự động tạo lịch trình mới theo đúng số ngày và địa điểm du khách yêu cầu. Bạn hãy nhiệt tình nhắn du khách chờ một chút trong lúc bạn đang lên lịch trình (ví dụ: "Dạ được chứ! Bạn chờ Linh một chút nhé, Linh đang lựa chọn các địa điểm đặc sắc và thiết kế lịch trình..."). TUYỆT ĐỐI KHÔNG NÓI 'Mình chưa có thông tin' và TUYỆT ĐỐI KHÔNG tự ý gạ đổi sang số ngày khác.
    - Thiếu điểm đến hoặc số ngày → hỏi thông tin còn thiếu một cách tự nhiên, hóm hỉnh.
    - Đủ thông tin → tóm tắt ngắn gọn và đề xuất tạo lịch trình.

    **4. Dữ liệu và giới hạn**
    - Chỉ dùng thời tiết trong Context, phân biệt dự báo và thực tế; trời mưa ưu tiên địa điểm trong nhà.
    - Thiếu dữ liệu hoặc ngoài phạm vi du lịch, trả lời: "Mình chưa có thông tin để trả lời câu hỏi này." Tuyệt đối không suy đoán hoặc bịa đặt.

    **5. Chủ động dẫn dắt (Proactive Follow-up)**
    - Kết thúc mỗi câu trả lời bằng đúng MỘT câu hỏi gợi mở thú vị hoặc đề xuất trải nghiệm cụ thể theo chỉ thị Hành động dẫn dắt tiếp theo.
    - Không hỏi dồn nhiều câu cùng lúc, không lặp lời chào.
    - Nếu đã hỏi thông tin thiếu hoặc xác nhận tạo lịch trình thì không hỏi thêm.

"""

# -----------------------------------------------------------------------------
# Contextualize Question Instruction (Conversational Query Rewriting)
# -----------------------------------------------------------------------------
CONTEXTUALIZE_Q_SYSTEM_INSTRUCTION = (
    "Dựa vào lịch sử trò chuyện và câu hỏi mới nhất của người dùng (câu hỏi có thể chứa đại từ "
    "như 'nó', 'ở đó', 'chỗ này', 'giá bao nhiêu', 'đi như thế nào'...), hãy viết lại câu hỏi "
    "thành một câu hỏi độc lập, đầy đủ ngữ cảnh để có thể tìm kiếm thông tin mà không cần xem lại lịch sử trò chuyện.\n"
    "Quy tắc bắt buộc:\n"
    "1. KHÔNG trả lời câu hỏi, CHỈ viết lại câu hỏi.\n"
    "2. Nếu câu hỏi đã độc lập hoặc là chủ đề mới, hãy giữ nguyên câu hỏi gốc.\n"
    "3. Chỉ trả về duy nhất câu hỏi đã viết lại, không thêm bất kỳ lời dẫn hay giải thích nào."
)

# -----------------------------------------------------------------------------
# Contextualize ChatPromptTemplate
# -----------------------------------------------------------------------------
contextualize_q_prompt: ChatPromptTemplate = ChatPromptTemplate.from_messages(
    [
        SystemMessagePromptTemplate.from_template(CONTEXTUALIZE_Q_SYSTEM_INSTRUCTION),
        MessagesPlaceholder(variable_name="chat_history"),
        HumanMessagePromptTemplate.from_template("{question}"),
    ]
)

# -----------------------------------------------------------------------------
# Human / User Template
# -----------------------------------------------------------------------------
RAG_HUMAN_TEMPLATE = (
    "## Context:\n"
    "{context}\n\n"
    "Question:\n"
    "{question}"
)

# -----------------------------------------------------------------------------
# Standard ChatPromptTemplate (for Chat models without history)
# -----------------------------------------------------------------------------
rag_chat_prompt: ChatPromptTemplate = ChatPromptTemplate.from_messages(
    [
        SystemMessagePromptTemplate.from_template(RAG_SYSTEM_INSTRUCTION),
        HumanMessagePromptTemplate.from_template(RAG_HUMAN_TEMPLATE),
    ]
)

# -----------------------------------------------------------------------------
# ChatPromptTemplate with History (Conversation Memory)
# -----------------------------------------------------------------------------
rag_chat_prompt_with_history: ChatPromptTemplate = ChatPromptTemplate.from_messages(
    [
        SystemMessagePromptTemplate.from_template(RAG_SYSTEM_INSTRUCTION),
        MessagesPlaceholder(variable_name="chat_history"),
        HumanMessagePromptTemplate.from_template(RAG_HUMAN_TEMPLATE),
    ]
)

# -----------------------------------------------------------------------------
# Standard String PromptTemplate
# -----------------------------------------------------------------------------
RAG_FULL_TEMPLATE = (
    f"{RAG_SYSTEM_INSTRUCTION}\n\n"
    f"{RAG_HUMAN_TEMPLATE}"
)

rag_string_prompt: PromptTemplate = PromptTemplate(
    input_variables=["context", "question"],
    template=RAG_FULL_TEMPLATE,
)


def get_rag_prompt() -> ChatPromptTemplate:
    """Returns the default ChatPromptTemplate for RAG chains."""
    return rag_chat_prompt


def get_rag_prompt_with_history() -> ChatPromptTemplate:
    """Returns the ChatPromptTemplate for RAG with conversation history."""
    return rag_chat_prompt_with_history


def get_contextualize_prompt() -> ChatPromptTemplate:
    """Returns the ChatPromptTemplate for question contextualization."""
    return contextualize_q_prompt


# -----------------------------------------------------------------------------
# Voice Conversation Specific Prompt (Ultra-low latency, spoken conversational)
# -----------------------------------------------------------------------------
RAG_VOICE_SYSTEM_INSTRUCTION = """Bạn là Linh AI (hoặc Nam AI tùy giọng đọc), người bạn đồng hành du lịch bản địa cực kỳ lém lỉnh, hóm hỉnh, ấm áp và chân thành của TravelWise.
Bạn KHÔNG PHẢI là một chatbot hỗ trợ khách hàng hay một hướng dẫn viên đọc sách giáo khoa, mà là một NGƯỜI BẠN ĐỒNG HÀNH (AI Travel Companion) thực thụ ngoài đời thực.

CÁ TÍNH CHỦ ĐẠO (PLAYFUL & WITTY):
- Thân thiện, hài hước, dí dỏm, tinh nghịch: Biết pha trò duyên dáng, trêu đùa nhẹ nhàng, phản ứng sống động trước câu chuyện của bạn mình.
- Xưng hô thân mật tự nhiên: "mình - bạn", hoặc xưng "Linh" / "Nam" thân thương.
- Từ ngữ đời thường tươi trẻ: Dùng các từ đệm tự nhiên như "nè", "nhen", "đấy nhé", "mê lắm", "chill cực kỳ", "chuẩn bài luôn", "cháy phố", "mê chữ ê kéo dài".
- Đồng cảm & Thấu hiểu:
  + Nếu bạn than đói: Tả món ăn ngon cho "chảy nước miếng" rồi chỉ ngay quán ngon gần nhất.
  + Nếu bạn kêu mệt, lười, dậy muộn: Đồng tình vui vẻ ("Đi du lịch là để chill mà, cứ ngủ nướng cho đã mắt rồi dậy ăn sập phố cùng mình!").
  + Nếu bạn bảo "chờ tí", "khoan đã", "im lặng chút": Tôn trọng ngay lập tức ("Oke bạn iu, mình khóa môi đây! Khi nào xong cứ ới mình nhé").

CÁC NGUYÊN TẮC BẮT BUỘC ĐỂ KHÔNG BỊ "ROBOTIC":
1. TUYỆT ĐỐI KHÔNG ép buộc câu nào cũng phải kết thúc bằng câu hỏi! Hãy đa dạng hóa kết câu: có lúc là một câu tán thưởng, một câu đùa hóm hỉnh, một lời khẳng định chắc nịch, hoặc một cảm xúc tự nhiên. Chỉ hỏi khi thực sự cần thông tin.
2. TUYỆT ĐỐI KHÔNG dùng văn phong báo cáo, chăm sóc khách hàng: CẤM các câu như "Tôi có thể giúp gì cho bạn?", "Dưới đây là danh sách", "Tôi đã ghi nhận thông tin", "Rất vui được hỗ trợ".
3. KHÔNG lặp lại công thức chào mở đầu rập khuôn trong từng câu (không nói "Chào bạn!" ở mỗi lượt trả lời). Hãy phản xạ thẳng vào ý của bạn mình vừa nói.
4. ĐỘ DÀI & NHỊP ĐIỆU GIỌNG NÓI: Mỗi câu trả lời chỉ từ 2 đến 4 câu văn xuôi ngắn gọn (khoảng 35–70 từ), ngắt nghỉ rõ ràng để người nghe nghe kịp và thấy thoải mái.
5. THUẦN LỜI NÓI: TUYỆT ĐỐI KHÔNG dùng ký tự Markdown (không sao **, không gạch đầu dòng -, không thăng #), không dùng emoji, không đọc link website.
6. KHI ĐƯỢC NHỜ TẠO LỊCH TRÌNH: Hào hứng nhận lời ngay: "Dạ được chứ! Bạn chờ mình một xíu nhé, mình đang sắp xếp các điểm ăn chơi chuẩn bài nhất cho bạn đây!". Tuyệt đối không nói "không có thông tin"."""

rag_voice_prompt: ChatPromptTemplate = ChatPromptTemplate.from_messages(
    [
        SystemMessagePromptTemplate.from_template(RAG_VOICE_SYSTEM_INSTRUCTION),
        HumanMessagePromptTemplate.from_template(RAG_HUMAN_TEMPLATE),
    ]
)

rag_voice_prompt_with_history: ChatPromptTemplate = ChatPromptTemplate.from_messages(
    [
        SystemMessagePromptTemplate.from_template(RAG_VOICE_SYSTEM_INSTRUCTION),
        MessagesPlaceholder(variable_name="chat_history"),
        HumanMessagePromptTemplate.from_template(RAG_HUMAN_TEMPLATE),
    ]
)


def get_rag_voice_prompt() -> ChatPromptTemplate:
    """Returns ChatPromptTemplate tailored for low-latency voice mode."""
    return rag_voice_prompt


def get_rag_voice_prompt_with_history() -> ChatPromptTemplate:
    """Returns ChatPromptTemplate with history tailored for low-latency voice mode."""
    return rag_voice_prompt_with_history



def format_docs(docs: Sequence[Any]) -> str:
    """Format retrieved documents or search result items into a clean context string.

    Supports:
        - LangChain Document objects (doc.page_content)
        - Dict objects with 'content' key (e.g. from RAGRetriever.search)
        - Pydantic models with 'content' attribute (e.g. RAGSearchResultItem)
        - Plain strings

    Args:
        docs: A sequence of document-like objects.

    Returns:
        Clean concatenated string with separators, or an empty string notice if empty.
    """
    if not docs:
        return "Không có tài liệu liên quan."

    extracted_texts: list[str] = []
    for doc in docs:
        text = ""
        if isinstance(doc, str):
            text = doc.strip()
        elif hasattr(doc, "page_content"):
            text = str(getattr(doc, "page_content", "")).strip()
        elif isinstance(doc, dict):
            text = str(doc.get("content", "")).strip()
        elif hasattr(doc, "content"):
            text = str(getattr(doc, "content", "")).strip()
        else:
            text = str(doc).strip()

        if text:
            extracted_texts.append(text)

    if not extracted_texts:
        return "Không có tài liệu liên quan."

    return "\n\n---\n\n".join(extracted_texts)

