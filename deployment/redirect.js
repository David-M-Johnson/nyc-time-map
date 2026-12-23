export default {
  fetch(request) {
    const dest = new URL(request.url)
    dest.protocol = 'https:'
    dest.host = 'nycmap.davidmcqueston.com'
    dest.port = ''
    return Response.redirect(dest.href, 308)
  }
}
