#if defined(AI_MAKER_CAM_BOARD) || defined(AI_MAKER_UNIFIED_BOARD)
#include "esp_hardware.h"
#include <esp_random.h>
#include <esp_timer.h>
#include <esp_rom_crc.h>
#include <lwip/sockets.h>
#include <WiFi.h>
#include <algorithm>
#include <cstring>

namespace ai_maker {
namespace {
constexpr uint16_t kCameraPort = 8492;
constexpr char kBearer[] = "Bearer ";
esp_err_t denyWebViewer(httpd_req_t* request) {
  httpd_resp_set_status(request, "403 Forbidden");
  httpd_resp_sendstr(request, "Viewer not allowed");
  return ESP_FAIL;
}

constexpr char kCameraPage[] = R"WEB(<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ESP32-S3 CAM 预览</title>
<style>
body{margin:0;background:#0f151c;color:#eef3f8;font:16px system-ui,sans-serif}
main{max-width:800px;margin:5vh auto;padding:0 18px} h1{font-size:1.6rem}
canvas{display:block;width:100%;aspect-ratio:4/3;background:#080a0d;border-radius:10px}
footer{display:flex;justify-content:space-between;align-items:center;margin-top:14px}
button{padding:8px 14px;border:1px solid #8da3ba;border-radius:7px;background:#1d3046;color:white;font:inherit}
</style>
<main><h1>ESP32-S3 CAM 预览</h1><canvas width="160" height="120" aria-label="实时相机画面"></canvas>
<footer><span id="state" role="status">正在连接</span><button type="button">暂停</button></footer></main>
<script>
const canvas=document.querySelector('canvas'), ctx=canvas.getContext('2d');
const state=document.querySelector('#state'), toggle=document.querySelector('button');
const crcTable=Uint32Array.from({length:256},(_,i)=>{
  for(let j=0;j<8;j++) i=(i>>>1)^((i&1)?0xedb88320:0);
  return i>>>0;
});
let playing=true, last=0, count=0, since=performance.now();
toggle.onclick=()=>{
  playing=!playing;
  toggle.textContent=playing?'暂停':'继续';
  state.textContent=playing?'正在连接':'已暂停';
};
async function preview(){
  if(!playing||document.hidden){setTimeout(preview,250);return;}
  const controller=new AbortController();
  const deadline=setTimeout(()=>controller.abort(),5000);
  try{
    const response=await fetch('/frame',{cache:'no-store',signal:controller.signal});
    if(!response.ok) throw Error('HTTP '+response.status);
    const head=response.headers, w=Number(head.get('X-Camera-Width')), h=Number(head.get('X-Camera-Height'));
    const stride=Number(head.get('X-Camera-Stride')), size=Number(head.get('Content-Length'));
    if(head.get('X-Camera-Format')!=='rgb565'||head.get('X-Camera-Byte-Order')!=='big'||
       !Number.isInteger(w)||!Number.isInteger(h)||w<1||h<1||w>320||h>240||stride!==w*2||size!==h*stride)
      throw Error('帧格式异常');
    const raw=new Uint8Array(await response.arrayBuffer());
    if(raw.length!==size) throw Error('帧长度异常');
    let crc=0xffffffff;
    for(const b of raw) crc=(crc>>>8)^crcTable[(crc^b)&255];
    if(((crc^0xffffffff)>>>0)!==Number(head.get('X-Camera-Crc32'))) throw Error('帧校验失败');
    if(playing){
      if(canvas.width!==w||canvas.height!==h){canvas.width=w;canvas.height=h;}
      const image=ctx.createImageData(w,h), rgba=image.data;
      for(let i=0,j=0;i<raw.length;i+=2,j+=4){
        const v=(raw[i]<<8)|raw[i+1], r=v>>>11, g=(v>>>5)&63, b=v&31;
        rgba[j]=(r<<3)|(r>>>2); rgba[j+1]=Math.round(((g<<2)|(g>>>4))*0.94);
        rgba[j+2]=(b<<3)|(b>>>2); rgba[j+3]=255;
      }
      ctx.putImageData(image,0,0);
      count++;
      const now=performance.now();
      if(now-since>=1000||last===0){
        state.textContent=w+'×'+h+' RGB565 · '+(count*1000/(now-since)).toFixed(1)+' 帧/秒';
        count=0;since=now;
      }
      last=Number(head.get('X-Camera-Frame'));
      canvas.dataset.frame=String(last);
    }
    setTimeout(preview,10);
  }catch(error){
    if(playing){state.textContent='画面中断，正在重试';last=0;count=0;since=performance.now();}
    setTimeout(preview,1000);
  }finally{clearTimeout(deadline);}
}
preview();
</script></html>)WEB";
}

const char* EspHardware::startCameraWifi(CameraFormat format, std::string& token, uint16_t& port) {
  if (camera_http_) return "RESOURCE_CONFLICT";
  int driver_error = 0;
  if (const char* error = initializeCamera(format, driver_error)) return error;
  std::array<uint8_t, 16> random{};
  esp_fill_random(random.data(), random.size());
  constexpr char hex[] = "0123456789abcdef";
  for (size_t i = 0; i < random.size(); ++i) {
    camera_token_[2 * i] = hex[random[i] >> 4];
    camera_token_[2 * i + 1] = hex[random[i] & 15];
  }
  if (const char* error = openCameraHttp(kCameraPort, false)) return error;
  token = camera_token_.data();
  port = kCameraPort;
  return nullptr;
}

bool EspHardware::loadCameraWebEnabled() {
  return storage_ready_ && preferences_.getBool("camera_web_on", true);
}

bool EspHardware::saveCameraWebEnabled(bool enabled) {
  return storage_ready_ && preferences_.putBool("camera_web_on", enabled) == 1;
}

const char* EspHardware::startCameraWeb(const std::string& local) {
  if (camera_http_) return "RESOURCE_CONFLICT";
  in_addr local_addr{};
  const auto mask = static_cast<uint32_t>(WiFi.subnetMask());
  if (inet_pton(AF_INET, local.c_str(), &local_addr) != 1 ||
      local_addr.s_addr != static_cast<uint32_t>(WiFi.localIP()) || !mask)
    return "CAMERA_WEB_ADDRESS_INVALID";
  int driver_error = 0;
  if (const char* error = initializeCamera(CameraFormat::Rgb565, driver_error)) return error;
  camera_web_host_ = local;
  camera_web_mask_ = mask;
  camera_web_network_ = local_addr.s_addr & mask;
  camera_web_frame_ms_.store(0);
  return openCameraHttp(80, true);
}

bool EspHardware::cameraWebReceiving(uint32_t now_ms) const {
  const auto last = camera_web_frame_ms_.load();
  return last != 0 && static_cast<uint32_t>(now_ms - last) < 4000;
}

const char* EspHardware::openCameraHttp(uint16_t port, bool web) {
  camera_wifi_frame_id_ = 0;
  httpd_config_t config = HTTPD_DEFAULT_CONFIG();
  config.server_port = port;
  config.ctrl_port = kCameraPort + 1;
  config.stack_size = 6144;
  config.max_uri_handlers = web ? 2 : 1;
  config.max_open_sockets = 2;
  config.lru_purge_enable = web;
  config.max_resp_headers = web ? 12 : 10;
  config.recv_wait_timeout = 2;
  config.send_wait_timeout = 2;
  if (httpd_start(&camera_http_, &config) != ESP_OK) return "CAMERA_WIFI_SERVER_FAILED";
  httpd_uri_t endpoint{};
  endpoint.uri = "/frame";
  endpoint.method = HTTP_GET;
  endpoint.handler = cameraHttpFrame;
  endpoint.user_ctx = this;
  if (httpd_register_uri_handler(camera_http_, &endpoint) != ESP_OK)
    return "CAMERA_WIFI_SERVER_FAILED";
  if (web) {
    endpoint.uri = "/";
    endpoint.handler = cameraHttpPage;
    if (httpd_register_uri_handler(camera_http_, &endpoint) != ESP_OK)
      return "CAMERA_WIFI_SERVER_FAILED";
  }
  return nullptr;
}

bool EspHardware::stopCameraWifi() {
  // The HTTP task owns the camera while this server is running. Join it first.
  if (camera_http_ && httpd_stop(camera_http_) != ESP_OK) return false;
  camera_http_ = nullptr;
  camera_token_.fill(0);
  camera_web_host_.clear();
  camera_web_network_ = 0;
  camera_web_mask_ = 0;
  camera_web_frame_ms_.store(0);
  return true;
}

bool EspHardware::cameraRequestAllowed(httpd_req_t* request, bool frame) const {
  if (request->content_len) return false;
  if (!camera_web_host_.empty()) {
    char host[19]{};
    if (httpd_req_get_hdr_value_str(request, "Host", host, sizeof(host)) != ESP_OK ||
        (camera_web_host_ != host && camera_web_host_ + ":80" != host)) return false;
    if (frame && httpd_req_get_hdr_value_len(request, "Sec-Fetch-Site")) {
      char site[16]{};
      if (httpd_req_get_hdr_value_str(request, "Sec-Fetch-Site", site, sizeof(site)) != ESP_OK ||
          (std::strcmp(site, "same-origin") != 0 && std::strcmp(site, "none") != 0)) return false;
    }
    sockaddr_storage peer{};
    socklen_t length = sizeof(peer);
    if (getpeername(httpd_req_to_sockfd(request), reinterpret_cast<sockaddr*>(&peer), &length) != 0)
      return false;
    uint32_t address;
    if (peer.ss_family == AF_INET && length >= sizeof(sockaddr_in)) {
      address = reinterpret_cast<const sockaddr_in&>(peer).sin_addr.s_addr;
    } else if (peer.ss_family == AF_INET6 && length >= sizeof(sockaddr_in6)) {
      const auto& mapped = reinterpret_cast<const sockaddr_in6&>(peer).sin6_addr;
      if (!IN6_IS_ADDR_V4MAPPED(&mapped)) return false;
      std::memcpy(&address, &mapped.s6_addr[12], sizeof(address));
    } else return false;
    return (address & camera_web_mask_) == camera_web_network_;
  }
  char auth[sizeof(kBearer) + 32]{};
  if (httpd_req_get_hdr_value_len(request, "Authorization") != sizeof(auth) - 1 ||
      httpd_req_get_hdr_value_str(request, "Authorization", auth, sizeof(auth)) != ESP_OK) return false;
  unsigned difference = 0;
  for (size_t i = 0; i < sizeof(kBearer) - 1; ++i) difference |= auth[i] ^ kBearer[i];
  for (size_t i = 0; i < 32; ++i) difference |= auth[sizeof(kBearer) - 1 + i] ^ camera_token_[i];
  return difference == 0;
}

esp_err_t EspHardware::cameraHttpPage(httpd_req_t* request) {
  const auto& board = *static_cast<EspHardware*>(request->user_ctx);
  if (!board.cameraRequestAllowed(request, false)) return denyWebViewer(request);
  httpd_resp_set_type(request, "text/html; charset=utf-8");
  httpd_resp_set_hdr(request, "Cache-Control", "no-store");
  httpd_resp_set_hdr(request, "X-Frame-Options", "DENY");
  httpd_resp_set_hdr(request, "X-Content-Type-Options", "nosniff");
  httpd_resp_set_hdr(request, "Content-Security-Policy",
                    "default-src 'none'; connect-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'");
  return httpd_resp_send(request, kCameraPage, sizeof(kCameraPage) - 1);
}

esp_err_t EspHardware::cameraHttpFrame(httpd_req_t* request) {
  auto& board = *static_cast<EspHardware*>(request->user_ctx);
  if (!board.cameraRequestAllowed(request, true)) {
    if (!board.camera_web_host_.empty()) return denyWebViewer(request);
    httpd_resp_set_status(request, "401 Unauthorized");
    httpd_resp_sendstr(request, "Unauthorized");
    return ESP_FAIL;
  }
  return board.sendCameraHttpFrame(request, board.camera_wifi_frame_id_, !board.camera_web_host_.empty());
}

esp_err_t EspHardware::sendCameraHttpFrame(httpd_req_t* request, uint32_t& sequence, bool track,
                                          bool require_qvga, bool reduce, bool fresh) {
  CameraFrame frame;
  const char* error = fresh ? takeFreshCameraFrame(frame, esp_timer_get_time()) : takeCameraFrame(frame);
  if (!error && require_qvga && (frame.width != kCameraQvgaWidth || frame.height != kCameraQvgaHeight))
    error = "CAMERA_QVGA_UNAVAILABLE";
  // This task owns the frame until returnCameraFrame(), so reduction can be done in place.
  if (!error && reduce && !reduceCameraPreview(frame, camera_buffer_->buf)) error = "CAMERA_FRAME_INVALID";
  if (error) {
    returnCameraFrame();
#ifdef AI_MAKER_UNIFIED_BOARD
    // Reopen the dashboard JPEG mode on the next request after a capture fault.
    if (track && camera_format_ == CameraFormat::Jpeg && !releaseCameraInternal())
      error = "CAMERA_RELEASE_FAILED";
#endif
    httpd_resp_set_status(request, "503 Service Unavailable");
    return httpd_resp_sendstr(request, error);
  }
  const auto sent = sendCameraHttpBody(request, frame, sequence, track);
  returnCameraFrame();
  return sent;
}

esp_err_t EspHardware::sendCameraHttpBody(httpd_req_t* request, const CameraFrame& frame,
                                         uint32_t& sequence, bool track, bool photo) {
  if (++sequence == 0) ++sequence;
  const auto id = std::to_string(sequence);
  const auto width = std::to_string(frame.width), height = std::to_string(frame.height);
  const auto sensor = std::to_string(frame.sensor_pid);
  const auto stride = std::to_string(frame.width * 2);
  const auto* pixels = reinterpret_cast<const char*>(frame.bytes);
  const auto crc = std::to_string(esp_rom_crc32_le(0, frame.bytes, frame.size));
  const auto age_ms = std::clamp<int64_t>((esp_timer_get_time() - cameraFrameTimeUs()) / 1000, 0, UINT32_MAX);
  const auto age = std::to_string(age_ms);
  httpd_resp_set_type(request, track && frame.format == CameraFormat::Jpeg ? "image/jpeg" : "application/octet-stream");
  httpd_resp_set_hdr(request, "Cache-Control", "no-store");
  if (track) {
    httpd_resp_set_hdr(request, "Cross-Origin-Resource-Policy", "same-origin");
    httpd_resp_set_hdr(request, "X-Content-Type-Options", "nosniff");
#ifdef AI_MAKER_UNIFIED_BOARD
    if (dashboard_camera_wide_) httpd_resp_set_hdr(request, "X-Camera-View", "wide");
#endif
  }
  httpd_resp_set_hdr(request, "X-Camera-Frame", id.c_str());
  httpd_resp_set_hdr(request, "X-Camera-Format", frame.format == CameraFormat::Jpeg ? "jpeg" : "rgb565");
  httpd_resp_set_hdr(request, "X-Camera-Width", width.c_str());
  httpd_resp_set_hdr(request, "X-Camera-Height", height.c_str());
  httpd_resp_set_hdr(request, "X-Camera-Sensor", sensor.c_str());
  httpd_resp_set_hdr(request, "X-Camera-Crc32", crc.c_str());
  httpd_resp_set_hdr(request, "X-Camera-Age-Ms", age.c_str());
  if (frame.format == CameraFormat::Rgb565) {
    httpd_resp_set_hdr(request, "X-Camera-Stride", stride.c_str());
    httpd_resp_set_hdr(request, "X-Camera-Byte-Order", "big");
  }
  const auto mark_sent = [&]() {
    const auto now = millis();
    camera_web_frame_ms_.store(now);
#ifdef AI_MAKER_UNIFIED_BOARD
    if (frame.format == CameraFormat::Jpeg && camera_size_ == FRAMESIZE_QVGA)
      dashboard_jpeg_used_ms_.store(now);
#endif
  };
#ifdef AI_MAKER_UNIFIED_BOARD
  if (photo) {
    // Transfer the owned frame in bounded chunks, so local control can cancel it.
    constexpr size_t kChunkBytes = 16 * 1024;
    const auto bytes = std::to_string(frame.size);
    httpd_resp_set_hdr(request, "X-Camera-Bytes", bytes.c_str());
    const auto filename = "attachment; filename=\"esp32-cam-" + width + "x" + height + ".jpg\"";
    if (frame.format == CameraFormat::Jpeg) httpd_resp_set_hdr(request, "Content-Disposition", filename.c_str());
    const auto until = esp_timer_get_time() + 150000000LL;
    for (size_t offset = 0; offset < frame.size; offset += kChunkBytes) {
      if (!dashboard_camera_.load() || esp_timer_get_time() >= until) return ESP_FAIL;
      const auto sent = httpd_resp_send_chunk(request, pixels + offset, std::min(kChunkBytes, frame.size - offset));
      if (sent != ESP_OK) return sent;
    }
    if (!dashboard_camera_.load() || esp_timer_get_time() >= until) return ESP_FAIL;
    const auto sent = httpd_resp_send_chunk(request, nullptr, 0);
    if (sent == ESP_OK && track) mark_sent();
    return sent;
  }
#else
  (void)photo;
#endif
  const auto sent = httpd_resp_send(request, pixels, frame.size);
  if (sent == ESP_OK && track) mark_sent();
  return sent;
}
}  // namespace ai_maker
#endif
