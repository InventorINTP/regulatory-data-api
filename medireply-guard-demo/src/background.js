/* MediReply Guard — 서비스 워커 (최소 구성: 최초 설치 시 기본 설정 저장 후 설정 화면 안내) */
// 경로는 확장 루트 기준 절대경로로 적는다(서비스워커 URL 기준 상대경로 해석에 기대지 않음).
importScripts('/src/lib/settings.js');

chrome.runtime.onInstalled.addListener(function (details) {
  if (details.reason !== 'install') return;
  self.MRG.loadSettings().then(function (s) {
    return self.MRG.saveSettings(s);
  }).then(function () {
    chrome.runtime.openOptionsPage();
  });
});
