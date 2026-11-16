import { HttpClient } from '@angular/common/http';
import { Injectable } from '@angular/core';
import { Observable } from 'rxjs';

import { environment } from '../../environments/environment';

@Injectable({ providedIn: 'root' })
export class DocumentosService {
  private urlDocumentos = environment.documentosUrl;

  constructor(private http: HttpClient) {}

  public descargarDocumento(idDocumento: string): Observable<ArrayBuffer> {
    return this.http.get(this.urlDocumentos + '?id_documento=' + idDocumento + '&user=svc_portal', {
      responseType: 'arraybuffer',
    });
  }

  public subirDocumento(archivo: FormData): Observable<unknown> {
    return this.http.post(this.urlDocumentos + '/recursos/publico', archivo);
  }
}
