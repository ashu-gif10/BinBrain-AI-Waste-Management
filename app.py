from datetime import datetime, timezone
import json
from pathlib import Path
import re

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

# Configuration
BASE_DIR = Path(__file__).resolve().parent
DIST_DIR = BASE_DIR / 'dist'
DATA_DIR = BASE_DIR / 'data'
CHAT_HISTORY_PATH = DATA_DIR / 'cityhub_chat_history.json'
MAX_CHAT_HISTORY = 60
MAX_MESSAGE_LENGTH = 700
UNKNOWN_RESPONSE = 'I could not understand your query clearly.'

app = Flask(__name__, static_folder=None)
CORS(app)

app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB
DATA_DIR.mkdir(exist_ok=True)


def _load_chat_history():
    """Load a small bounded chat history file; corrupt files are ignored safely."""
    if not CHAT_HISTORY_PATH.exists():
        return []
    try:
        data = json.loads(CHAT_HISTORY_PATH.read_text(encoding='utf-8'))
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def _save_chat_turn(user_message, assistant_response, source='chat'):
    history = _load_chat_history()
    history.append({
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'source': source,
        'message': user_message,
        'response': assistant_response,
    })
    CHAT_HISTORY_PATH.write_text(
        json.dumps(history[-MAX_CHAT_HISTORY:], indent=2),
        encoding='utf-8',
    )


INTENT_KEYWORDS = {
    'greeting': {
        'hello', 'hi', 'hey', 'namaste', 'good morning', 'good evening',
    },
    'classification': {
        'classify', 'classification', 'category', 'which bin', 'what bin',
        'dispose', 'throw', 'where should', 'detect', 'image', 'photo',
    },
    'recycling': {
        'recycle', 'recycling', 'recyclable', 'reuse', 'segregate',
        'clean and dry', 'mrf', 'material recovery',
    },
    'biodegradable': {
        'biodegradable', 'compost', 'organic', 'green bin',
        'food waste', 'decompose',
    },
    'hazardous': {
        'hazardous', 'dangerous', 'battery', 'batteries', 'chemical',
        'paint', 'syringe', 'needle', 'bulb', 'tube light', 'e-waste',
        'ewaste', 'electronic',
    },
    'smart_monitoring': {
        'smart bin', 'smart city', 'monitoring', 'sensor', 'overflow',
        'fill level', 'route', 'truck', 'ward', 'collection', 'dashboard',
        'alert', 'telemetry', 'contamination',
    },
    'ai_detection': {
        'ai', 'model', 'confidence', 'prediction', 'detect waste',
        'waste detection', 'upload', 'camera',
    },
}

ITEM_GUIDE = {
    'banana peel': ('Biodegradable', 'Put it in the green bin or compost it.'),
    'vegetable peel': ('Biodegradable', 'Put it in the green bin or compost it.'),
    'fruit peel': ('Biodegradable', 'Put it in the green bin or compost it.'),
    'leftover food': ('Biodegradable', 'Put it in the green bin or compost it.'),
    'leaves': ('Biodegradable', 'Compost them or use the green waste bin.'),
    'paper': ('Recyclable', 'Recycle only if it is clean and dry.'),
    'cardboard': ('Recyclable', 'Flatten it and keep it clean and dry for recycling.'),
    'plastic bottle': ('Recyclable', 'Empty and rinse it before placing it in the recycling bin.'),
    'glass bottle': ('Recyclable', 'Rinse it and place it in the glass/recycling stream if available.'),
    'metal can': ('Recyclable', 'Empty and rinse it before recycling.'),
    'battery': ('Hazardous', 'Do not put it in regular bins. Use an e-waste or hazardous collection point.'),
    'paint': ('Hazardous', 'Use hazardous waste collection; do not pour it into drains.'),
    'syringe': ('Hazardous', 'Use a puncture-proof sharps container and medical waste collection.'),
    'bulb': ('Hazardous', 'Use e-waste or hazardous collection, especially for CFL/tube lights.'),
    'phone': ('Hazardous', 'Treat it as e-waste and send it to an authorized e-waste collector.'),
}


def _normalize_text(message):
    text = ' '.join(str(message or '').strip().lower().split())
    text = text.replace('_', ' ')
    text = re.sub(r'[^a-z0-9\s-]', ' ', text)
    return ' '.join(text.split())


def _contains_phrase(text, phrase):
    if ' ' in phrase or '-' in phrase:
        return phrase in text
    return re.search(rf'\b{re.escape(phrase)}\b', text) is not None


def _find_item(text):
    for item, guidance in ITEM_GUIDE.items():
        if _contains_phrase(text, item):
            return item, guidance
    return None, None


def _detect_intents(text):
    scores = {}
    for intent, keywords in INTENT_KEYWORDS.items():
        score = sum(1 for keyword in keywords if _contains_phrase(text, keyword))
        if score:
            scores[intent] = score
    return scores


def _best_intent(scores):
    if not scores:
        return None
    priority = [
        'hazardous',
        'biodegradable',
        'recycling',
        'classification',
        'ai_detection',
        'smart_monitoring',
        'greeting',
    ]
    return max(scores, key=lambda intent: (scores[intent], -priority.index(intent)))


def _assistant_response(message):
    """Fast, intent-based assistant for waste-management questions."""
    original = ' '.join(str(message or '').strip().split())
    text = _normalize_text(original)

    if not original:
        return 'Please ask a waste management question so I can help.'

    item, item_guidance = _find_item(text)
    scores = _detect_intents(text)
    intent = _best_intent(scores)

    if item_guidance and (intent in {'classification', 'recycling', 'biodegradable', 'hazardous'} or not intent):
        category, instruction = item_guidance
        return f'{item.title()} is usually {category}. {instruction}'

    if intent == 'greeting':
        return (
            'Hello, I am CityHub Assistant. Ask me about waste classification, recycling, '
            'hazardous waste, AI detection, or smart bin monitoring.'
        )

    if intent == 'hazardous':
        if item_guidance:
            category, instruction = item_guidance
            return f'{item.title()} is {category}. {instruction}'
        return (
            'Hazardous waste includes batteries, chemicals, paint, syringes, bulbs, and e-waste. '
            'Do not mix it with regular waste; use authorized hazardous or e-waste collection.'
        )

    if intent == 'biodegradable':
        return (
            'Biodegradable waste breaks down naturally. Examples are food scraps, fruit peels, leaves, '
            'and garden waste. Put it in the green bin or compost it.'
        )

    if intent == 'recycling':
        return (
            'Recycle only clean and dry materials. Paper, cardboard, glass, metal cans, and rinsed bottles '
            'are commonly recyclable. Food-soiled or mixed-material items may need local residual handling.'
        )

    if intent == 'classification':
        return (
            'For classification, share the waste item name or upload a clear photo. The system classifies waste as '
            'Biodegradable, Recyclable, or Hazardous.'
        )

    if intent == 'ai_detection':
        return (
            'The AI waste detection system works best with one clear, centered item in good light. '
            'It returns a category and confidence score; low confidence means the image should be retaken.'
        )

    if intent == 'smart_monitoring':
        return (
            'Smart waste monitoring tracks bin fill levels, sensor updates, overflow alerts, contamination, '
            'and route priorities so collection teams can service urgent bins first.'
        )

    return UNKNOWN_RESPONSE


def _read_message_from_request(*keys):
    payload = request.get_json(silent=True) or {}
    for key in keys:
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ''


def _chat_payload(source):
    message = _read_message_from_request('message', 'query', 'text', 'transcript')
    if not message:
        return jsonify({
            'success': False,
            'error': 'EmptyMessage',
            'message': 'Please enter a question before sending.',
        }), 400

    if len(message) > MAX_MESSAGE_LENGTH:
        return jsonify({
            'success': False,
            'error': 'MessageTooLong',
            'message': f'Please keep the question under {MAX_MESSAGE_LENGTH} characters.',
        }), 413

    response = _assistant_response(message)
    _save_chat_turn(message, response, source=source)
    return jsonify({
        'success': True,
        'query': message,
        'response': response,
        'source': source,
    }), 200


@app.route('/api/health', methods=['GET'])
def health():
    """Health check endpoint."""
    return jsonify({
        'status': 'healthy',
        'service': 'BinBrain City Hub',
    }), 200


@app.route('/chat', methods=['POST'])
@app.route('/api/chat', methods=['POST'])
def chat():
    """Typed CityHub Assistant query endpoint."""
    return _chat_payload('chat')


@app.route('/voice-query', methods=['POST'])
@app.route('/api/voice-query', methods=['POST'])
def voice_query():
    """Voice transcript endpoint. Speech-to-text happens safely in the browser."""
    return _chat_payload('voice')


@app.route('/', defaults={'path': ''})
@app.route('/<path:path>')
def serve_frontend(path: str):
    """
    Serve the built Vite app and support client-side routing.
    Any non-API route falls back to index.html.
    """
    if path.startswith('api/'):
        return jsonify({'error': 'Not Found'}), 404

    target = DIST_DIR / path if path else DIST_DIR / 'index.html'
    if target.exists() and target.is_file():
        return send_from_directory(DIST_DIR, path or 'index.html')

    index_file = DIST_DIR / 'index.html'
    if index_file.exists():
        return send_from_directory(DIST_DIR, 'index.html')

    return jsonify({
        'error': 'Frontend build not found',
        'message': 'Run `npm run build` in the project root to generate dist/.',
    }), 404


if __name__ == '__main__':
    app.run(debug=True, host='localhost', port=5000)
