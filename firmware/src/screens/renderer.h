// Renderizador de layouts: redesenha só os widgets cujo conteúdo mudou.
#pragma once
#include <stdint.h>

#include "layout_model.h"

// Fonte de valores para os widgets (implementada pelo app: DataStore + valores calculados).
class ValueSource {
 public:
  virtual ~ValueSource() = default;
  virtual const char* str(const char* key) = 0;          // nullptr = ausente
  virtual bool num(const char* key, float* out) = 0;
};

class Renderer {
 public:
  void setLayout(const Layout* layout);  // força redesenho completo
  void invalidate() { full_ = true; }
  // Região reservada (ex.: aviso de volume): widgets que a tocam não são desenhados.
  void setMask(int16_t x, int16_t y, int16_t w, int16_t h);
  // Libera a região: limpa com o fundo do layout e redesenha os widgets que a tocam.
  void clearMask();
  bool masked() const { return maskW_ > 0; }
  bool pendingFull() const { return full_; }
  void tick(uint32_t nowMs, ValueSource& src);
  const Layout* layout() const { return layout_; }
  uint32_t lastFrameUs() const { return lastFrameUs_; }
  uint32_t maxFrameUs() const { return maxFrameUs_; }
  uint32_t frames() const { return frames_; }
  uint32_t slow20() const { return slow20_; }  // quadros > 20 ms
  uint32_t slow40() const { return slow40_; }  // quadros > 40 ms
  uint32_t maxWidgetUs() const { return maxWidgetUs_; }
  const char* slowestWidget() const { return slowestWidget_; }
  void resetStats() { maxFrameUs_ = frames_ = slow20_ = slow40_ = maxWidgetUs_ = 0; slowestWidget_[0] = 0; }

 private:
  struct State {
    uint32_t sig;
    uint32_t textHash;
    int16_t textW;
    uint32_t scrollT0;
    int32_t lastOffset;
    uint32_t rsig;  // regras/visibilidade resolvidas
    bool shown;
  };
  struct Res {
    uint32_t fg, bg;
    bool visible;
  };
  bool condTrue(const Cond& c, ValueSource& src);
  void resolve(const Widget& w, uint32_t now, ValueSource& src, Res& r);
  bool fraction(const Widget& w, ValueSource& src, float* value, float* frac);
  void drawValue(const Widget& w, State& st, uint32_t now, ValueSource& src, bool force);
  void drawTextStr(const Widget& w, State& st, uint32_t now, char* text, size_t cap, bool force);
  void gaugeCenter(const Widget& w, State& st, ValueSource& src, bool warn, int r0, bool force);
  Res res_[MAX_WIDGETS] = {};
  void drawWidget(const Widget& w, State& st, uint32_t now, ValueSource& src, bool force);
  void drawText(const Widget& w, State& st, uint32_t now, ValueSource& src, bool force);
  void drawBarLike(const Widget& w, State& st, ValueSource& src, bool force);
  void drawIcon(const Widget& w, State& st, uint32_t now, ValueSource& src, bool force);
  void drawArtwork(const Widget& w, State& st, ValueSource& src, bool force);
  void drawTile(const Widget& w, State& st, ValueSource& src, bool force);
  void drawGauge(const Widget& w, State& st, ValueSource& src, bool force);
  void drawShift(const Widget& w, State& st, uint32_t now, ValueSource& src, bool force);
  void widgetText(const Widget& w, ValueSource& src, char* out, size_t cap);

  const Layout* layout_ = nullptr;
  State states_[MAX_WIDGETS] = {};
  bool full_ = true;
  bool forceW_[MAX_WIDGETS] = {};
  int16_t maskX_ = 0, maskY_ = 0, maskW_ = 0, maskH_ = 0;
  bool touchesMask(const Widget& w) const;
  uint32_t lastFrameUs_ = 0, maxFrameUs_ = 0;
  uint32_t frames_ = 0, slow20_ = 0, slow40_ = 0, maxWidgetUs_ = 0;
  char slowestWidget_[16] = "";
};
