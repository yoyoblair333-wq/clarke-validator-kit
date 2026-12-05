class FetchHTMLContent(gl.Contract):
    html_content: str

    def __init__(self):
        self.html_content = ""

    @gl.public.write
    def fetch_html_content(self) -> typing.Any:
        def fetch_web_url_html() -> str:
            return gl.nondet.web.render("https://example.com/", mode='html')

        self.html_content = gl.eq_principle.strict_eq(fetch_web_url_html)
        
    @gl.public.view
    def show_html_content(self) -> str:       
        return self.html_content
