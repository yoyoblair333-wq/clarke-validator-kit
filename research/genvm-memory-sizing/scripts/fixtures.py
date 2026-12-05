"""Local fixtures: a static page server and an OpenAI-compatible LLM stub.

python3 -I fixtures.py page <ip> <port> <dir>
python3 -I fixtures.py llm <port>
"""
import http.server
import json
import sys
import threading


class Page(http.server.SimpleHTTPRequestHandler):
	def log_message(self, *a):
		pass


class Llm(http.server.BaseHTTPRequestHandler):
	def log_message(self, *a):
		pass

	def do_POST(self):
		n = int(self.headers.get('content-length', '0'))
		self.rfile.read(n)
		body = json.dumps({
			'id': 'stub-1', 'object': 'chat.completion', 'created': 0, 'model': 'stub-model',
			'choices': [{'index': 0, 'finish_reason': 'stop',
				'message': {'role': 'assistant', 'content': 'OK'}}],
			'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2},
		}).encode()
		self.send_response(200)
		self.send_header('content-type', 'application/json')
		self.send_header('content-length', str(len(body)))
		self.end_headers()
		self.wfile.write(body)


def main():
	kind = sys.argv[1]
	if kind == 'page':
		ip, port, d = sys.argv[2], int(sys.argv[3]), sys.argv[4]
		h = lambda *a, **k: Page(*a, directory=d, **k)
		srv = http.server.ThreadingHTTPServer((ip, port), h)
	else:
		srv = http.server.ThreadingHTTPServer(('127.0.0.1', int(sys.argv[2])), Llm)
	srv.serve_forever()


if __name__ == '__main__':
	main()
